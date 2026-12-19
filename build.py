"""一键打包：生成 dist/JSON转CSV.exe（需要 PyInstaller）。

用法：py build.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
NAME = "JSON转CSV"


def main() -> int:
    os.chdir(ROOT)
    for folder in ("build", "dist", "__pycache__"):
        shutil.rmtree(os.path.join(ROOT, folder), ignore_errors=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name", NAME,
        "--icon", os.path.join(ROOT, "assets", "icon.ico"),
        "--version-file", os.path.join(ROOT, "version_info.txt"),
        "--add-data", os.path.join(ROOT, "assets") + ";assets",
        # tkinterdnd2 自带 tkdnd 二进制，必须整体收集，否则拖拽失效
        "--collect-all", "tkinterdnd2",
        "--exclude-module", "numpy",
        "--exclude-module", "PIL",
        "--exclude-module", "pytest",
        "--distpath", os.path.join(ROOT, "dist"),
        "--workpath", os.path.join(ROOT, "build"),
        "--specpath", os.path.join(ROOT, "build"),
        os.path.join(ROOT, "app.py"),
    ]
    print("$", " ".join(cmd))
    result = subprocess.run(cmd)
    if result.returncode != 0:
        return result.returncode

    exe = os.path.join(ROOT, "dist", NAME + ".exe")
    size = os.path.getsize(exe) / 1024 / 1024
    print(f"\n打包完成：{exe}（{size:.1f} MB）")
    shutil.rmtree(os.path.join(ROOT, "build"), ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
