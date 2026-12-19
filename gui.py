"""JSON 转 CSV 桌面工具的图形界面（Tkinter）。"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from core import ConvertError, Dataset, Options, export_csv, preview

try:  # 可选：支持拖拽文件
    from tkinterdnd2 import DND_FILES, TkinterDnD
except Exception:  # pragma: no cover
    DND_FILES = None
    TkinterDnD = None


FONT = "Microsoft YaHei UI"
BG = "#EDEFF3"
CARD = "#FFFFFF"
TEXT = "#1F2328"
MUTED = "#6B7280"
FAINT = "#9CA3AF"
BORDER = "#DFE3E9"
ACCENT = "#2563EB"
ACCENT_DARK = "#1D4ED8"
ACCENT_SOFT = "#EFF4FF"
ROW_ALT = "#FAFBFC"

ARRAY_LABELS = {
    "拼接为一个单元格": "join",
    "展开为多列": "columns",
    "保留 JSON 文本": "json",
}
DELIM_LABELS = {
    "逗号  ,": ",",
    "分号  ;": ";",
    "制表符 Tab": "\t",
    "竖线  |": "|",
}
ENC_LABELS = {
    "UTF-8 带 BOM（Excel 推荐）": "utf-8-sig",
    "UTF-8（无 BOM）": "utf-8",
    "GBK（兼容老版 Office）": "gbk",
}


class App:
    def __init__(self, root: tk.Tk, initial_path: str | None = None):
        self.root = root
        self.ds: Dataset | None = None
        self.node_index = 0
        self.columns: list[str] = []
        self.row_count = 0
        self._preview_job: str | None = None
        self._queue: queue.Queue = queue.Queue()
        self._busy = False
        self._dnd = DND_FILES is not None and hasattr(root, "drop_target_register")

        root.title("JSON 转 CSV")
        root.geometry("1160x720")
        root.minsize(980, 640)
        root.configure(bg=BG)
        self._apply_icon()
        self._init_style()
        self._build()
        self._wire_dnd()
        root.bind("<Control-o>", lambda _e: self.pick_file())
        root.bind("<Control-s>", lambda _e: self.export_csv())
        self._set_status("就绪" + ("　·　可以把 JSON 文件直接拖到窗口里" if self._dnd else ""))
        if initial_path:
            root.after(80, lambda: self.load_path(initial_path))

    # ------------------------------------------------------------------ 样式

    def _apply_icon(self) -> None:
        icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.ico")
        if os.path.exists(icon):
            try:
                self.root.iconbitmap(default=icon)
            except tk.TclError:
                pass

    def _init_style(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(".", font=(FONT, 9), background=BG, foreground=TEXT)
        style.configure("TFrame", background=BG)
        style.configure("TLabel", background=BG, foreground=TEXT)

        style.configure(
            "TCombobox",
            fieldbackground=CARD,
            background=CARD,
            foreground=TEXT,
            arrowcolor=MUTED,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            padding=(6, 4),
            relief="flat",
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", CARD), ("disabled", "#F6F7F9")],
            foreground=[("disabled", FAINT)],
            selectbackground=[("readonly", CARD)],
            selectforeground=[("readonly", TEXT)],
            bordercolor=[("focus", ACCENT), ("hover", "#C9D4E8")],
        )
        style.configure(
            "TEntry",
            fieldbackground=CARD,
            foreground=TEXT,
            bordercolor=BORDER,
            lightcolor=BORDER,
            darkcolor=BORDER,
            insertcolor=TEXT,
            padding=(6, 4),
        )
        style.map("TEntry", bordercolor=[("focus", ACCENT)])
        style.configure(
            "TCheckbutton",
            background=CARD,
            foreground=TEXT,
            focuscolor=CARD,
            font=(FONT, 9),
        )
        style.map("TCheckbutton", background=[("active", CARD)],
                  indicatorcolor=[("selected", ACCENT), ("!selected", CARD)])

        style.configure(
            "Treeview",
            background=CARD,
            fieldbackground=CARD,
            foreground=TEXT,
            rowheight=27,
            font=(FONT, 9),
            borderwidth=0,
        )
        style.configure(
            "Treeview.Heading",
            background="#F7F8FA",
            foreground=MUTED,
            font=(FONT, 9, "bold"),
            relief="flat",
            padding=(8, 7),
        )
        style.map(
            "Treeview.Heading",
            background=[("active", "#F0F2F5")],
        )
        style.map(
            "Treeview",
            background=[("selected", ACCENT_SOFT)],
            foreground=[("selected", ACCENT_DARK)],
        )
        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

        style.configure(
            "Vertical.TScrollbar",
            background="#E9EBEF",
            troughcolor=CARD,
            bordercolor=CARD,
            arrowcolor=MUTED,
            width=10,
            relief="flat",
        )
        style.configure(
            "Horizontal.TScrollbar",
            background="#E9EBEF",
            troughcolor=CARD,
            bordercolor=CARD,
            arrowcolor=MUTED,
            width=10,
            relief="flat",
        )
        style.configure(
            "TProgressbar",
            background=ACCENT,
            troughcolor="#E9EBEF",
            bordercolor="#E9EBEF",
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=4,
        )

    # -------------------------------------------------------------- 构建界面

    def _card(self, parent: tk.Misc) -> tk.Frame:
        return tk.Frame(parent, bg=CARD, highlightbackground=BORDER,
                        highlightthickness=1, bd=0)

    def _button(self, parent: tk.Misc, text: str, command, kind: str = "primary",
                **kw) -> tk.Button:
        palette = {
            "primary": (ACCENT, "#FFFFFF", ACCENT_DARK),
            "ghost": (CARD, TEXT, "#F1F3F6"),
            "quiet": (BG, MUTED, "#E8EAEE"),
        }
        bg, fg, hover = palette[kind]
        options = dict(
            text=text, command=command, bg=bg, fg=fg,
            activebackground=hover, activeforeground=fg,
            relief="flat", bd=0, highlightthickness=0,
            font=(FONT, 9, "bold" if kind == "primary" else "normal"),
            cursor="hand2", padx=14, pady=7,
        )
        options.update(kw)
        btn = tk.Button(parent, **options)
        if kind != "primary":
            btn.configure(highlightbackground=BORDER, highlightthickness=1)
        btn.bind("<Enter>", lambda e: btn.configure(bg=hover))
        btn.bind("<Leave>", lambda e: btn.configure(bg=bg))
        return btn

    def _checkbox(self, parent: tk.Misc, text: str, var: tk.BooleanVar) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent, text=text, variable=var, command=self._schedule_preview,
            bg=CARD, fg=TEXT, activebackground=CARD, activeforeground=TEXT,
            selectcolor=CARD, bd=0, highlightthickness=0, font=(FONT, 9),
            cursor="hand2", anchor="w", padx=0,
        )

    def _build(self) -> None:
        root = self.root

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=24, pady=(18, 12))
        title_box = tk.Frame(header, bg=BG)
        title_box.pack(side="left")
        tk.Label(title_box, text="JSON 转 CSV", font=(FONT, 17, "bold"),
                 bg=BG, fg=TEXT).pack(anchor="w")
        tk.Label(title_box, text="把 JSON 数据整理成 Excel 能直接打开的表格",
                 font=(FONT, 9), bg=BG, fg=MUTED).pack(anchor="w", pady=(3, 0))

        actions = tk.Frame(header, bg=BG)
        actions.pack(side="right")
        self.btn_open = self._button(actions, "打开 JSON 文件", self.pick_file, "primary")
        self.btn_open.pack(side="left", padx=(0, 8))
        self.btn_paste = self._button(actions, "粘贴 JSON", self.open_paste, "ghost")
        self.btn_paste.pack(side="left")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=24)
        body.columnconfigure(0, minsize=336)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 14))

        # ---- 底部导出按钮
        self.btn_export = self._button(left, "导出 CSV 文件", self.export_csv, "primary",
                                       font=(FONT, 10, "bold"), pady=11)
        self.btn_export.pack(side="bottom", fill="x", pady=(12, 0))

        # ---- 选项卡片
        opt = self._card(left)
        opt.pack(side="top", fill="x", pady=(14, 0))
        inner = tk.Frame(opt, bg=CARD)
        inner.pack(fill="x", padx=16, pady=(14, 16))
        tk.Label(inner, text="转换设置", font=(FONT, 10, "bold"),
                 bg=CARD, fg=TEXT).grid(row=0, column=0, columnspan=2, sticky="w",
                                        pady=(0, 10))
        inner.columnconfigure(1, weight=1)

        def row(r: int, label: str, widget: tk.Widget) -> None:
            tk.Label(inner, text=label, bg=CARD, fg=MUTED, font=(FONT, 9),
                     anchor="w", width=9).grid(row=r, column=0, sticky="w", pady=5)
            widget.grid(row=r, column=1, sticky="ew", pady=5)

        self.cb_node = ttk.Combobox(inner, state="disabled", width=20)
        self.cb_node.bind("<<ComboboxSelected>>", self._on_node_change)
        row(1, "数据节点", self.cb_node)

        self.en_sep = ttk.Entry(inner, width=8)
        self.en_sep.insert(0, ".")
        row(2, "层级分隔符", self.en_sep)

        self.cb_array = ttk.Combobox(inner, state="readonly",
                                     values=list(ARRAY_LABELS))
        self.cb_array.current(0)
        row(3, "数组字段", self.cb_array)

        self.en_null = ttk.Entry(inner, width=8)
        row(4, "空值显示为", self.en_null)

        self.cb_delim = ttk.Combobox(inner, state="readonly",
                                     values=list(DELIM_LABELS))
        self.cb_delim.current(0)
        row(5, "字段分隔符", self.cb_delim)

        self.cb_enc = ttk.Combobox(inner, state="readonly",
                                   values=list(ENC_LABELS))
        self.cb_enc.current(0)
        row(6, "文件编码", self.cb_enc)

        checks = tk.Frame(inner, bg=CARD)
        checks.grid(row=7, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.var_quote = tk.BooleanVar(value=False)
        self.var_guard = tk.BooleanVar(value=False)
        self.chk_quote = self._checkbox(checks, "所有字段加引号", self.var_quote)
        self.chk_quote.pack(anchor="w")
        self.chk_guard = self._checkbox(checks, "防止 Excel 公式注入", self.var_guard)
        self.chk_guard.pack(anchor="w", pady=(2, 0))

        for widget in (self.cb_array, self.cb_delim, self.cb_enc):
            widget.bind("<<ComboboxSelected>>", self._schedule_preview)
        self.en_sep.bind("<KeyRelease>", self._schedule_preview)
        self.en_null.bind("<KeyRelease>", self._schedule_preview)

        # ---- 文件信息卡片
        info = self._card(left)
        info.pack(side="top", fill="x", pady=(14, 0))
        box = tk.Frame(info, bg=CARD)
        box.pack(fill="x", padx=16, pady=14)
        tk.Label(box, text="当前文件", bg=CARD, fg=FAINT,
                 font=(FONT, 8)).pack(anchor="w")
        self.lbl_name = tk.Label(box, text="未选择文件", bg=CARD, fg=TEXT,
                                 font=(FONT, 10, "bold"), anchor="w", justify="left")
        self.lbl_name.pack(anchor="w", pady=(4, 0), fill="x")
        self.lbl_meta = tk.Label(box, text="点击右上角按钮，或把文件拖进窗口",
                                 bg=CARD, fg=MUTED, font=(FONT, 8), anchor="w")
        self.lbl_meta.pack(anchor="w", pady=(3, 0), fill="x")

        # ---- 预览卡片
        prev = self._card(body)
        prev.grid(row=0, column=1, sticky="nsew")
        prev.columnconfigure(0, weight=1)
        prev.rowconfigure(1, weight=1)

        phead = tk.Frame(prev, bg=CARD)
        phead.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        tk.Label(phead, text="数据预览", font=(FONT, 10, "bold"),
                 bg=CARD, fg=TEXT).pack(side="left")
        self.lbl_state = tk.Label(phead, text="", bg=CARD, fg=FAINT, font=(FONT, 8))
        self.lbl_state.pack(side="right")

        wrap = tk.Frame(prev, bg=CARD)
        wrap.grid(row=1, column=0, sticky="nsew", padx=(1, 0), pady=(0, 1))
        wrap.columnconfigure(0, weight=1)
        wrap.rowconfigure(0, weight=1)

        self.tree = ttk.Treeview(wrap, show="headings", selectmode="browse")
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree.tag_configure("odd", background=CARD)
        self.tree.tag_configure("even", background=ROW_ALT)

        self.ysb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.ysb.grid(row=0, column=1, sticky="ns")
        self.xsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.tree.xview)
        self.xsb.grid(row=1, column=0, sticky="ew")
        self.tree.configure(yscrollcommand=self.ysb.set, xscrollcommand=self.xsb.set)
        self.ysb.grid_remove()
        self.xsb.grid_remove()

        self.empty = tk.Label(
            wrap, text="还没有数据\n\n打开一个 .json 文件，或把文件拖到这里",
            bg=CARD, fg=FAINT, font=(FONT, 10), justify="center")
        self.empty.grid(row=0, column=0, columnspan=2, sticky="nsew")
        self.empty.lift()

        # ---- 状态栏
        bar = tk.Frame(root, bg=BG)
        bar.pack(fill="x", padx=24, pady=(10, 12))
        self.lbl_status = tk.Label(bar, text="", bg=BG, fg=MUTED, font=(FONT, 8),
                                   anchor="w")
        self.lbl_status.pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=120)
        tk.Label(bar, text="CSV 由本地程序生成，数据不会上传",
                 bg=BG, fg=FAINT, font=(FONT, 8)).pack(side="right")

    def _wire_dnd(self) -> None:
        if not self._dnd:
            return
        try:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            self._dnd = False

    # ------------------------------------------------------------------ 选项

    def _options(self) -> Options:
        sep = self.en_sep.get() or "."
        return Options(
            sep=sep,
            array_mode=ARRAY_LABELS.get(self.cb_array.get(), "join"),
            null_text=self.en_null.get(),
            delimiter=DELIM_LABELS.get(self.cb_delim.get(), ","),
            encoding=ENC_LABELS.get(self.cb_enc.get(), "utf-8-sig"),
            quote_all=self.var_quote.get(),
            formula_guard=self.var_guard.get(),
        )

    def _root_path(self) -> tuple[str, ...]:
        if not self.ds or not self.ds.candidates:
            return ()
        index = min(self.node_index, len(self.ds.candidates) - 1)
        return self.ds.candidates[index][1]

    # ------------------------------------------------------------------ 载入

    def pick_file(self) -> None:
        path = filedialog.askopenfilename(
            title="选择 JSON 文件",
            filetypes=[("JSON 文件", "*.json *.jsonl *.txt *.ndjson"),
                       ("所有文件", "*.*")],
        )
        if path:
            self.load_path(path)

    def load_path(self, path: str) -> None:
        try:
            ds = Dataset(path=path)
        except ConvertError as exc:
            messagebox.showerror("无法读取文件", str(exc))
            return
        except OSError as exc:
            messagebox.showerror("无法读取文件", f"{exc}")
            return
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("无法读取文件", f"{type(exc).__name__}: {exc}")
            return
        self._load_dataset(ds)

    def _load_dataset(self, ds: Dataset) -> None:
        self.ds = ds
        name = ds.name
        if len(name) > 42:
            name = name[:20] + "…" + name[-18:]
        self.lbl_name.configure(text=name)
        self.lbl_meta.configure(text=f"{ds.kind_text()}　·　{ds.size_text()}")

        labels = [item[0] for item in ds.candidates]
        self.cb_node.configure(values=labels, state="readonly")
        self.cb_node.current(ds.default_index)
        self.node_index = ds.default_index
        if len(labels) <= 1:
            self.cb_node.configure(state="disabled")
        self._run_preview()

    def _on_node_change(self, _event=None) -> None:
        if not self.ds:
            return
        self.node_index = self.cb_node.current()
        self._run_preview()

    def _on_drop(self, event) -> None:
        try:
            paths = self.root.tk.splitlist(event.data)
        except Exception:
            paths = [event.data]
        if not paths:
            return
        target = paths[0].strip("{}")
        if os.path.isdir(target):
            self._set_status("请拖入 JSON 文件，而不是文件夹")
            return
        self.load_path(target)

    # ------------------------------------------------------------------ 预览

    def _schedule_preview(self, _event=None) -> None:
        if self._preview_job:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(260, self._run_preview)

    def _run_preview(self) -> None:
        self._preview_job = None
        if not self.ds:
            return
        opts = self._options()
        limit = 200
        try:
            columns, rows, truncated = preview(self.ds, self._root_path(), opts, limit)
        except ConvertError as exc:
            self._clear_tree()
            self._show_empty(f"解析失败\n{exc}")
            self.lbl_state.configure(text="")
            self._set_status(str(exc))
            return
        except Exception as exc:  # noqa: BLE001
            self._clear_tree()
            self._show_empty(f"解析失败\n{type(exc).__name__}: {exc}")
            self.lbl_state.configure(text="")
            self._set_status(f"{type(exc).__name__}: {exc}")
            return

        if not columns:
            self._clear_tree()
            self._show_empty("没有解析到字段\n换个「数据节点」试试")
            self.lbl_state.configure(text="")
            return

        self._hide_empty()
        self.row_count = len(rows)
        self._fill_tree(columns, rows)
        self.columns = columns

        more = "（还有更多行）" if truncated else ""
        shown = min(len(columns), 60)
        extra = f"，仅显示前 {shown} 列" if len(columns) > 60 else ""
        self.lbl_state.configure(
            text=f"{len(columns)} 列 · 预览 {len(rows)} 行{more}{extra}")
        self._set_status(f"已读取 {len(rows)} 行{'（预览截断）' if truncated else ''}")

    def _sync_scrollbars(self) -> None:
        """内容放得下时隐藏滚动条，避免空表格也挂两条灰条。"""
        if not self.tree.get_children():
            self.ysb.grid_remove()
            self.xsb.grid_remove()
            return
        y0, y1 = self.tree.yview()
        if y1 - y0 > 0.999:
            self.ysb.grid_remove()
        elif not self.ysb.winfo_ismapped():
            self.ysb.grid()
        x0, x1 = self.tree.xview()
        if x1 - x0 > 0.999:
            self.xsb.grid_remove()
        elif not self.xsb.winfo_ismapped():
            self.xsb.grid()

    def _clear_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = ()
        self.ysb.grid_remove()
        self.xsb.grid_remove()
        self.columns = []
        self.row_count = 0

    def _show_empty(self, text: str) -> None:
        self.empty.configure(text=text)
        self.empty.grid()
        self.empty.lift()

    def _hide_empty(self) -> None:
        self.empty.grid_remove()

    def _fill_tree(self, columns: list[str], rows: list[list[str]]) -> None:
        self._clear_tree()
        shown = columns[:60]
        ids = [f"c{i}" for i in range(len(shown))]
        self.tree["columns"] = ids
        widths: dict[int, int] = {}
        for idx, name in enumerate(shown):
            longest = len(name)
            for row in rows[:40]:
                if idx < len(row):
                    longest = max(longest, len(row[idx]))
            widths[idx] = max(90, min(240, int(longest * 8.2) + 26))

        for idx, name in enumerate(shown):
            self.tree.heading(ids[idx], text=name, anchor="w")
            self.tree.column(ids[idx], width=widths[idx], minwidth=60,
                             anchor="w", stretch=False)

        for r, row in enumerate(rows):
            values = row[:len(shown)]
            self.tree.insert("", "end", values=values,
                             tags=("even" if r % 2 else "odd",))
        self.root.after_idle(self._sync_scrollbars)
        self.root.after(60, self._sync_scrollbars)

    # ------------------------------------------------------------------ 导出

    def export_csv(self) -> None:
        if self._busy:
            return
        if not self.ds:
            messagebox.showinfo("还没有数据", "请先打开一个 JSON 文件。")
            return
        base = os.path.splitext(self.ds.name)[0] or "data"
        path = filedialog.asksaveasfilename(
            title="保存 CSV 文件",
            defaultextension=".csv",
            initialfile=f"{base}.csv",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return

        self._set_busy(True, "正在分析字段…")
        args = (self.ds, path, self._root_path(), self._options())
        threading.Thread(target=self._export_worker, args=args, daemon=True).start()
        self.root.after(80, self._poll)

    def _export_worker(self, ds: Dataset, path: str, root_path: tuple[str, ...],
                       opts: Options) -> None:
        def progress(stage: str, count: int) -> None:
            self._queue.put(("progress", stage, count))

        try:
            rows, cols = export_csv(ds, path, root_path, opts, progress=progress)
        except ConvertError as exc:
            self._queue.put(("error", str(exc)))
        except PermissionError:
            self._queue.put(("error", "目标文件被占用，请关闭 Excel 或其他正在使用它的程序。"))
        except Exception as exc:  # noqa: BLE001
            self._queue.put(("error", f"{type(exc).__name__}: {exc}"))
        else:
            self._queue.put(("done", path, rows, cols))

    def _poll(self) -> None:
        try:
            while True:
                message = self._queue.get_nowait()
                kind = message[0]
                if kind == "progress":
                    _, stage, count = message
                    self._set_status(f"{stage}… {count:,} 行")
                elif kind == "done":
                    _, path, rows, cols = message
                    self._set_busy(False, f"已导出 {rows:,} 行 · {cols} 列")
                    self._on_export_done(path, rows, cols)
                    return
                elif kind == "error":
                    self._set_busy(False, "导出失败")
                    messagebox.showerror("导出失败", message[1])
                    return
        except queue.Empty:
            pass
        self.root.after(120, self._poll)

    def _on_export_done(self, path: str, rows: int, cols: int) -> None:
        self._set_busy(False, f"已导出 {rows:,} 行 · {cols} 列　→　{path}")
        answer = messagebox.askyesno(
            "导出完成",
            f"已写入 {rows:,} 行、{cols} 列：\n{path}\n\n要打开所在文件夹吗？",
        )
        if answer:
            self._open_folder(path)

    @staticmethod
    def _open_folder(path: str) -> None:
        try:
            if sys.platform == "win32":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", path])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ 状态

    def _set_status(self, text: str) -> None:
        self.lbl_status.configure(text=text)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self._busy = busy
        self._set_status(text or "就绪")
        state = "disabled" if busy else "normal"
        for btn in (self.btn_open, self.btn_paste, self.btn_export):
            btn.configure(state=state)
        if busy:
            self.progress.pack(side="left", padx=(12, 0))
            self.progress.start(14)
        else:
            self.progress.stop()
            self.progress.pack_forget()

    # ------------------------------------------------------------------ 粘贴

    def open_paste(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("粘贴 JSON")
        win.configure(bg=CARD)
        win.geometry("720x520")
        win.transient(self.root)
        win.grab_set()

        tk.Label(win, text="把 JSON 文本粘贴到下面，支持数组、对象或每行一个 JSON。",
                 bg=CARD, fg=MUTED, font=(FONT, 9)).pack(anchor="w", padx=18, pady=(16, 8))

        holder = tk.Frame(win, bg=CARD)
        holder.pack(fill="both", expand=True, padx=18)
        text = tk.Text(holder, wrap="none", font=("Consolas", 10), bg="#FBFBFC",
                       fg=TEXT, relief="flat", highlightthickness=1,
                       highlightbackground=BORDER, highlightcolor=ACCENT,
                       insertbackground=TEXT, padx=10, pady=8, undo=True)
        text.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(holder, orient="vertical", command=text.yview)
        sb.pack(side="right", fill="y")
        text.configure(yscrollcommand=sb.set)

        bar = tk.Frame(win, bg=CARD)
        bar.pack(fill="x", padx=18, pady=14)

        def confirm() -> None:
            raw = text.get("1.0", "end").strip()
            if not raw:
                messagebox.showwarning("内容为空", "请先粘贴 JSON 文本。", parent=win)
                return
            try:
                ds = Dataset(text=raw, name="粘贴的 JSON")
            except ConvertError as exc:
                messagebox.showerror("解析失败", str(exc), parent=win)
                return
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("解析失败", f"{type(exc).__name__}: {exc}", parent=win)
                return
            win.destroy()
            self._load_dataset(ds)

        self._button(bar, "转换这段数据", confirm, "primary").pack(side="right")
        self._button(bar, "取消", win.destroy, "ghost").pack(side="right", padx=(0, 8))
        text.focus_set()


def run(initial_path: str | None = None) -> None:
    if TkinterDnD is not None:
        try:
            root = TkinterDnD.Tk()
        except Exception:
            root = tk.Tk()
    else:
        root = tk.Tk()
    App(root, initial_path)
    root.mainloop()
