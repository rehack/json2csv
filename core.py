"""JSON -> CSV 转换核心逻辑，只依赖 Python 标准库，不涉及界面。

支持的输入形态：
  * 顶层数组        [{"a":1}, {"a":2}]
  * 包裹对象        {"code":0,"data":[{"a":1}]}      可指定任意数组节点
  * 单个对象        {"a":1,"b":2}                    转成一行
  * JSON Lines      每行一个 JSON 对象
"""

from __future__ import annotations

import csv
import io
import json
import os
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any, Callable, Iterator

CHUNK_SIZE = 1 << 16


class ConvertError(Exception):
    """转换过程中可以直接展示给用户的错误。"""


@dataclass
class Options:
    sep: str = "."              # 嵌套层级分隔符
    array_mode: str = "join"    # join | columns | json
    null_text: str = ""         # null 的显示文本
    delimiter: str = ","
    encoding: str = "utf-8-sig"
    newline: str = "\r\n"
    quote_all: bool = False
    formula_guard: bool = False


# ---------------------------------------------------------------------------
# 读取
# ---------------------------------------------------------------------------

def _iter_json_array(stream: io.TextIOBase) -> Iterator[Any]:
    """逐条解析顶层 JSON 数组，避免整份数据一次性载入内存。"""
    decoder = json.JSONDecoder()
    buf = ""
    pos = 0
    started = False
    eof = False

    while True:
        if not started:
            chunk = stream.read(CHUNK_SIZE)
            if not chunk:
                raise ConvertError("没有找到 JSON 数组起始符 [")
            buf += chunk
            idx = buf.find("[")
            if idx < 0:
                continue
            pos = idx + 1
            started = True

        while True:
            n = len(buf)
            while pos < n and buf[pos] in " \t\r\n,":
                pos += 1
            if pos >= n:
                break
            ch = buf[pos]
            if ch == "]":
                return
            try:
                item, end = decoder.raw_decode(buf, pos)
            except ValueError:
                break
            pos = end
            yield item

        if eof:
            rest = buf[pos:].strip(" \t\r\n,")
            if rest in ("", "]"):
                return
            raise ConvertError("JSON 解析失败：内容可能被截断，或格式不合法")
        chunk = stream.read(CHUNK_SIZE)
        if not chunk:
            eof = True
        else:
            buf = buf[pos:] + chunk
            pos = 0


def _iter_json_lines(stream: io.TextIOBase) -> Iterator[Any]:
    for lineno, line in enumerate(stream, 1):
        text = line.strip()
        if not text or text.startswith("//"):
            continue
        try:
            yield json.loads(text)
        except json.JSONDecodeError as exc:
            raise ConvertError(f"第 {lineno} 行不是合法 JSON：{exc.msg}") from exc


def _collect_record_arrays(node: Any, path: tuple[str, ...],
                           out: list[tuple[tuple[str, ...], int]], depth: int = 0) -> None:
    """找出所有「元素是对象」的数组，作为可选的数据节点。"""
    if depth > 8:
        return
    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, list):
                if value and isinstance(value[0], dict):
                    out.append((path + (str(key),), len(value)))
            elif isinstance(value, dict):
                _collect_record_arrays(value, path + (str(key),), out, depth + 1)


class Dataset:
    """一个 JSON 数据源，可被重复遍历（文件会被重新打开）。"""

    def __init__(self, path: str | None = None, text: str | None = None,
                 name: str | None = None):
        if not path and text is None:
            raise ConvertError("请先选择 JSON 文件，或粘贴 JSON 文本")
        self.path = path
        self.text = text
        self.name = name or (os.path.basename(path) if path else "粘贴的 JSON")
        self.kind = "lines"
        self.candidates: list[tuple[str, tuple[str, ...]]] = [("逐行 JSON（JSON Lines）", ())]
        self.default_index = 0
        self._obj: Any = None
        self.encoding = self._detect_encoding()
        self._probe()

    # -- 内部 ---------------------------------------------------------------

    def _read_head(self) -> str:
        if self.text is not None:
            return self.text[:CHUNK_SIZE]
        with open(self.path, "rb") as fh:
            return fh.read(CHUNK_SIZE).decode(self.encoding, errors="ignore")

    def _read_all(self) -> str:
        if self.text is not None:
            return self.text
        with open(self.path, "r", encoding=self.encoding, newline="") as fh:
            return fh.read()

    def _detect_encoding(self) -> str:
        """优先按 UTF-8 读取；失败时回退 GBK，兼容国内工具导出的 JSON。"""
        if self.text is not None or not self.path:
            return "utf-8-sig"
        with open(self.path, "rb") as fh:
            sample = fh.read(256 * 1024)
        try:
            sample.decode("utf-8")
            return "utf-8-sig"
        except UnicodeDecodeError:
            pass
        try:
            sample[:-4].decode("utf-8")
            return "utf-8-sig"
        except UnicodeDecodeError:
            return "gbk"

    def _probe(self) -> None:
        head = self._read_head().lstrip("\ufeff \t\r\n")
        if not head:
            raise ConvertError("内容为空，没有可转换的数据")

        if head[0] == "[":
            self.kind = "array"
            self.candidates = [("顶层数组（全部）", ())]
            return

        if head[0] == "{":
            try:
                obj = json.loads(self._read_all())
            except json.JSONDecodeError:
                self.kind = "lines"
                self.candidates = [("逐行 JSON（JSON Lines）", ())]
                return
            self.kind = "object"
            self._obj = obj
            found: list[tuple[tuple[str, ...], int]] = []
            _collect_record_arrays(obj, (), found)
            cands: list[tuple[str, tuple[str, ...]]] = [("整个对象（1 行）", ())]
            for path, count in found:
                cands.append((f"{'.'.join(path)}（{count} 条）", path))
            self.candidates = cands
            if found:
                # 多个候选时，默认选中记录最多的那个数组
                best = max(range(len(found)), key=lambda i: found[i][1])
                self.default_index = best + 1
            return

        self.kind = "lines"
        self.candidates = [("逐行 JSON（JSON Lines）", ())]

    # -- 对外 ---------------------------------------------------------------

    def iter_records(self, root_path: tuple[str, ...] = ()) -> Iterator[Any]:
        if self.kind == "array":
            if self.text is not None:
                yield from _iter_json_array(io.StringIO(self.text))
            else:
                with open(self.path, "r", encoding=self.encoding, newline="") as fh:
                    yield from _iter_json_array(fh)
            return

        if self.kind == "object":
            node = self._obj
            for key in root_path:
                if not isinstance(node, dict) or key not in node:
                    raise ConvertError(f"找不到数据节点：{'.'.join(root_path)}")
                node = node[key]
            if isinstance(node, list):
                for item in node:
                    yield item
            else:
                yield node
            return

        if self.text is not None:
            yield from _iter_json_lines(io.StringIO(self.text))
        else:
            with open(self.path, "r", encoding=self.encoding, newline="") as fh:
                yield from _iter_json_lines(fh)

    def size_text(self) -> str:
        if self.text is not None:
            raw = len(self.text.encode("utf-8", errors="ignore"))
        else:
            raw = os.path.getsize(self.path)
        if raw < 1024:
            return f"{raw} B"
        if raw < 1024 ** 2:
            return f"{raw / 1024:.1f} KB"
        return f"{raw / 1024 ** 2:.1f} MB"

    def kind_text(self) -> str:
        return {
            "array": "顶层数组",
            "object": "包裹对象",
            "lines": "JSON Lines",
        }.get(self.kind, self.kind)


# ---------------------------------------------------------------------------
# 扁平化
# ---------------------------------------------------------------------------

def _value_text(value: Any, opts: Options) -> str:
    if value is None:
        return opts.null_text
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _walk(node: dict, prefix: str, out: OrderedDict, opts: Options) -> None:
    for key, value in node.items():
        name = f"{prefix}{opts.sep}{key}" if prefix else str(key)
        if isinstance(value, dict):
            if value:
                _walk(value, name, out, opts)
        elif isinstance(value, list):
            if not value:
                if opts.array_mode == "json":
                    out[name] = "[]"
                elif opts.array_mode == "join":
                    out[name] = ""
            elif opts.array_mode == "json":
                out[name] = _value_text(value, opts)
            elif opts.array_mode == "columns":
                if isinstance(value[0], dict):
                    for i, item in enumerate(value):
                        sub = f"{name}{opts.sep}{i}"
                        if isinstance(item, dict):
                            _walk(item, sub, out, opts)
                        else:
                            out[sub] = _value_text(item, opts)
                else:
                    for i, item in enumerate(value):
                        out[f"{name}{opts.sep}{i}"] = _value_text(item, opts)
            else:  # join
                parts = []
                for item in value:
                    if isinstance(item, (dict, list)):
                        parts.append(json.dumps(item, ensure_ascii=False,
                                                separators=(",", ":")))
                    else:
                        parts.append(_value_text(item, opts))
                out[name] = ";".join(parts)
        else:
            out[name] = _value_text(value, opts)


def flatten_record(record: Any, opts: Options | None = None) -> "OrderedDict[str, str]":
    opts = opts or Options()
    out: OrderedDict[str, str] = OrderedDict()
    if isinstance(record, dict):
        _walk(record, "", out, opts)
    else:
        out["value"] = _value_text(record, opts)
    return out


# ---------------------------------------------------------------------------
# 列收集 / 预览 / 导出
# ---------------------------------------------------------------------------

def collect_columns(dataset: Dataset, root_path: tuple[str, ...], opts: Options,
                    progress: Callable[[int], None] | None = None) -> list[str]:
    seen: dict[str, None] = {}
    for i, record in enumerate(dataset.iter_records(root_path)):
        for key in flatten_record(record, opts):
            if key not in seen:
                seen[key] = None
        if progress and i and i % 5000 == 0:
            progress(i)
    return list(seen)


def preview(dataset: Dataset, root_path: tuple[str, ...], opts: Options,
            limit: int = 200) -> tuple[list[str], list[list[str]], bool]:
    records: list[OrderedDict[str, str]] = []
    truncated = False
    for i, record in enumerate(dataset.iter_records(root_path)):
        if i >= limit:
            truncated = True
            break
        records.append(flatten_record(record, opts))

    columns: list[str] = []
    seen: set[str] = set()
    for rec in records:
        for key in rec:
            if key not in seen:
                seen.add(key)
                columns.append(key)
    rows = [[rec.get(col, "") for col in columns] for rec in records]
    return columns, rows, truncated


def export_csv(dataset: Dataset, out_path: str, root_path: tuple[str, ...] = (),
               opts: Options | None = None,
               progress: Callable[[str, int], None] | None = None) -> tuple[int, int]:
    """返回 (数据行数, 列数)。progress(stage, count) 用于界面反馈。"""
    opts = opts or Options()
    say = progress or (lambda stage, count: None)

    say("分析字段", 0)
    columns = collect_columns(dataset, root_path, opts,
                              progress=lambda n: say("分析字段", n))
    if not columns:
        raise ConvertError("没有解析到任何字段，请检查 JSON 结构或切换数据节点")

    rows = 0
    try:
        with open(out_path, "w", encoding=opts.encoding, newline="") as fh:
            writer = csv.writer(
                fh,
                delimiter=opts.delimiter,
                quoting=csv.QUOTE_ALL if opts.quote_all else csv.QUOTE_MINIMAL,
                lineterminator=opts.newline,
            )
            writer.writerow(columns)
            say("写入数据", 0)
            for record in dataset.iter_records(root_path):
                flat = flatten_record(record, opts)
                row = [flat.get(col, "") for col in columns]
                if opts.formula_guard:
                    row = [("'" + cell) if cell[:1] in ("=", "+", "-", "@") else cell
                           for cell in row]
                writer.writerow(row)
                rows += 1
                if rows % 2000 == 0:
                    say("写入数据", rows)
    except UnicodeEncodeError as exc:
        raise ConvertError(
            f"当前编码（{opts.encoding}）无法表示部分字符，请改用 UTF-8 编码"
        ) from exc
    except LookupError as exc:
        raise ConvertError(f"不支持的编码：{opts.encoding}") from exc

    return rows, len(columns)
