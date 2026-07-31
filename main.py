"""IntelliCity 启动入口。

用法：
    python main.py

依赖：见 requirements.txt。首次运行前执行：
    pip install -r requirements.txt
"""

from __future__ import annotations

import logging
import sys
import tkinter as tk

# 把当前目录加入 sys.path，使 `core` / `gui` 包可被直接导入
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _setup_logging() -> None:
    # 终端完全静默：禁止任何日志输出到终端（包括 WARNING/ERROR）
    # 所有抓取/异常信息仅在 GUI 状态栏展示，终端不打印任何内容
    logging.basicConfig(
        level=logging.CRITICAL + 1,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def main() -> int:
    _setup_logging()

    # matplotlib 在无显示环境下的兜底（确保使用 TkAgg 后端）
    import matplotlib
    matplotlib.use("TkAgg")

    from gui.app import App

    root = tk.Tk()
    App(root).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
