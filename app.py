"""JSON 转 CSV —— 桌面工具入口。

用法：
    双击启动（无参数）           打开图形界面
    py app.py  data.json         打开界面并预载该文件
    py app.py  data.json -o out.csv  纯命令行转换
"""

from __future__ import annotations

import argparse
import os
import sys

from core import ConvertError, Dataset, Options, export_csv

APP_NAME = "JSON 转 CSV"


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="json2csv",
        description="把 JSON / JSON Lines 转换成 CSV 表格",
    )
    parser.add_argument("input", nargs="?", help="JSON 文件路径；省略则直接打开界面")
    parser.add_argument("-o", "--output", help="输出 CSV 路径；指定后使用命令行模式")
    parser.add_argument("--node", default="",
                        help="数据节点路径，例如 data.list（默认自动挑选记录最多的数组）")
    parser.add_argument("--sep", default=".", help="嵌套字段分隔符，默认 .")
    parser.add_argument("--array", default="join", choices=["join", "columns", "json"],
                        help="数组处理方式：join 拼接 / columns 展开多列 / json 原样保留")
    parser.add_argument("--delimiter", default=",", help="CSV 字段分隔符，默认 ,")
    parser.add_argument("--encoding", default="utf-8-sig",
                        help="输出编码，默认 utf-8-sig（Excel 友好）")
    parser.add_argument("--null-text", default="", help="null 的显示文本，默认空")
    parser.add_argument("--quote-all", action="store_true", help="所有字段都加双引号")
    parser.add_argument("--newline", default="\r\n", help="行尾换行符，默认 \\r\\n")
    return parser


def run_cli(args: argparse.Namespace) -> int:
    try:
        dataset = Dataset(path=args.input)
    except (ConvertError, OSError) as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 1

    if args.node:
        root_path = tuple(args.node.split("."))
    else:
        root_path = dataset.candidates[dataset.default_index][1]

    opts = Options(
        sep=args.sep,
        array_mode=args.array,
        null_text=args.null_text,
        delimiter=args.delimiter,
        encoding=args.encoding,
        newline=args.newline,
        quote_all=args.quote_all,
    )

    def progress(stage: str, count: int) -> None:
        if count and count % 5000 == 0:
            print(f"  {stage}… {count:,} 行", file=sys.stderr)

    try:
        rows, cols = export_csv(dataset, args.output, root_path, opts, progress=progress)
    except ConvertError as exc:
        print(f"转换失败：{exc}", file=sys.stderr)
        return 1

    print(f"完成：{rows:,} 行 × {cols} 列 -> {os.path.abspath(args.output)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.output:
        if not args.input:
            print("命令行模式需要指定输入文件", file=sys.stderr)
            return 2
        return run_cli(args)

    _enable_dpi_awareness()
    try:
        import gui
    except ImportError as exc:
        print(f"无法加载界面模块：{exc}", file=sys.stderr)
        print("请确认当前 Python 带有 tkinter，例如使用 py 启动器运行。", file=sys.stderr)
        return 1
    gui.run(args.input)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
