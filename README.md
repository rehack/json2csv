# JSON 转 CSV

一个完全本地运行的桌面小工具：把 JSON 数据整理成 Excel 能直接打开的 CSV 表格。不联网、不上传、不依赖任何在线服务。

![界面预览](docs/screenshot.png)

## 能处理什么

| 输入形态 | 示例 | 处理方式 |
| --- | --- | --- |
| 顶层数组 | `[{"id":1},{"id":2}]` | 每个对象一行 |
| 包裹对象 | `{"code":0,"data":{"list":[...]}}` | 自动找出对象数组，可在「数据节点」下拉框切换 |
| 单个对象 | `{"name":"张三","age":18}` | 转成一行 |
| JSON Lines | 每行一个 JSON 对象 | 逐行解析 |
| GBK 编码文件 | 国内工具导出的中文 JSON | 自动识别编码 |

嵌套字段会被压平，例如 `address.city` 变成一个独立的列。

## 功能

- **三种载入方式**：打开文件、拖拽文件进窗口、粘贴 JSON 文本
- **数据节点自动识别**：API 常见的 `{code, data: [...]}` 结构不用手工找路径；多个候选数组时可选记录最多的那个
- **数组字段三种处理**：
  - 拼接为一个单元格（`tags` → `vip;old`）
  - 展开为多列（`tags.0`、`tags.1`，对象数组则展开成 `orders.0.no` 等）
  - 保留 JSON 原文
- **可调选项**：层级分隔符、空值占位文本、字段分隔符（逗号/分号/Tab/竖线）、输出编码、全字段加引号、防 Excel 公式注入
- **实时预览**：改任何选项立即刷新，显示前 200 行
- **后台导出**：大文件不卡界面，完成提示并支持打开所在文件夹
- **大文件友好**：顶层数组流式解析，20 万条 / 23 MB 文件实测约 2.6 秒导出

## 运行

### 方式一：exe（无需 Python）

从 [v1.0.1 Release](https://github.com/rehack/json2csv/releases/latest) 下载 `JSON.CSV.exe`，双击即可。首次运行 Windows SmartScreen 可能提示「未知发布者」，选择「更多信息 → 仍要运行」。

也可以双击项目根目录的 `启动.bat`：有 exe 就优先用 exe，否则走源码模式。

### 方式二：源码

需要带 tkinter 的 Python（Windows 上推荐 `py` 启动器）。

```bash
py -m pip install tkinterdnd2   # 可选，仅用于拖拽；不装也能用按钮打开
py app.py                       # 打开界面
py app.py data.json             # 打开界面并预载文件
```

### 命令行模式

指定 `-o` 即进入纯命令行转换，适合批处理：

```bash
py app.py data.json -o out.csv
py app.py data.json -o out.csv --node data.list --array columns --sep _
py app.py data.json -o out.csv --delimiter ";" --encoding utf-8 --quote-all
```

| 参数 | 说明 | 默认 |
| --- | --- | --- |
| `--node` | 数据节点路径，如 `data.list` | 自动选记录最多的数组 |
| `--sep` | 嵌套层级分隔符 | `.` |
| `--array` | `join` / `columns` / `json` | `join` |
| `--delimiter` | CSV 字段分隔符 | `,` |
| `--encoding` | `utf-8-sig` / `utf-8` / `gbk` | `utf-8-sig` |
| `--null-text` | null 的显示文本 | 空 |
| `--quote-all` | 所有字段加双引号 | 关 |

## 自己打包 exe

```bash
py -m pip install pyinstaller tkinterdnd2
py build.py
```

产物在 `dist/JSON转CSV.exe`，约 16 MB。`build.py` 会自动清理旧的构建目录、嵌入图标和版本信息。

## 目录结构

```
app.py             GUI / CLI 入口
core.py            解析、扁平化、CSV 写出（纯标准库）
gui.py             Tkinter 界面
build.py           一键打包脚本
version_info.txt   exe 文件属性
assets/icon.ico    应用图标
sample/            示例 JSON
tools/             图标生成与开发截图辅助脚本
```

## Linux / macOS

核心转换逻辑 `core.py` 只依赖标准库，命令行模式可直接用 `python3 app.py input.json -o out.csv`。图形界面依赖 tkinter，Linux 上可能需要先安装 `python3-tk`；拖拽增强 `tkinterdnd2` 为可选项，缺失时自动降级。

## License

MIT
