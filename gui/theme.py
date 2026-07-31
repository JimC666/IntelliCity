"""GUI 主题与 matplotlib 中文字体配置。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk


# ---- 配色（浅色柔和）---------------------------------------------------
COLORS = {
    "bg":          "#f8fafc",   # 主背景（更柔和的浅灰白）
    "bg_alt":      "#ffffff",   # 次级背景（侧栏 / 卡片）
    "bg_panel":    "#ffffff",   # 面板背景
    "fg":          "#334155",   # 主文字（slate-700，柔和但仍高对比）
    "fg_dim":      "#94a3b8",   # 次级文字（slate-400，更柔和）
    "accent":      "#3b82f6",   # 主强调色（blue-500，更柔和的明蓝）
    "accent_2":    "#34d399",   # 成功（emerald-400，柔和青绿）
    "warning":     "#fbbf24",   # 警告（amber-400，柔和琥珀）
    "danger":      "#f87171",   # 危险（red-400，柔和红）
    "border":      "#edf2f7",   # 边框（更浅）
    # 数据系列色板（柔和明亮，浅底上易辨识且不刺眼）
    "series":      ["#3b82f6", "#34d399", "#f87171", "#fbbf24", "#a78bfa", "#22d3ee"],
}


def apply_theme(root: tk.Tk) -> ttk.Style:
    """应用全局浅色明快主题到根窗口，返回 style 实例。"""
    root.configure(bg=COLORS["bg"])
    style = ttk.Style(root)
    # 优先使用 clam 引擎，便于自定义颜色
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=COLORS["bg"], foreground=COLORS["fg"],
                    fieldbackground=COLORS["bg_alt"], bordercolor=COLORS["border"],
                    lightcolor=COLORS["border"], darkcolor=COLORS["border"],
                    troughcolor=COLORS["bg"], focuscolor=COLORS["accent"],
                    font=("Microsoft YaHei UI", 10))
    style.configure("TFrame", background=COLORS["bg"])
    style.configure("Card.TFrame", background=COLORS["bg_alt"], relief="flat")
    style.configure("TLabel", background=COLORS["bg"], foreground=COLORS["fg"])
    style.configure("Dim.TLabel", background=COLORS["bg"], foreground=COLORS["fg_dim"])
    style.configure("Title.TLabel", background=COLORS["bg"], foreground=COLORS["fg"],
                    font=("Microsoft YaHei UI", 16, "bold"))
    style.configure("H2.TLabel", background=COLORS["bg"], foreground=COLORS["fg"],
                    font=("Microsoft YaHei UI", 12, "bold"))
    style.configure("Metric.TLabel", background=COLORS["bg_alt"], foreground=COLORS["fg"],
                    font=("Microsoft YaHei UI", 20, "bold"))
    # 侧栏用更柔和的浅灰，与主背景形成层次
    SIDEBAR_BG = "#f1f5f9"
    style.configure("Sidebar.TFrame", background=SIDEBAR_BG)
    style.configure("Sidebar.TLabel", background=SIDEBAR_BG, foreground=COLORS["fg"])
    style.configure("Sidebar.Dim.TLabel", background=SIDEBAR_BG, foreground=COLORS["fg_dim"])

    # 按钮
    style.configure("TButton", background=COLORS["bg_alt"], foreground=COLORS["fg"],
                    bordercolor=COLORS["border"], focusthickness=1, padding=(10, 5))
    style.map("TButton",
              background=[("active", COLORS["accent"]), ("pressed", COLORS["accent"])],
              foreground=[("active", "#ffffff")])
    style.configure("Accent.TButton", background=COLORS["accent"], foreground="#ffffff",
                    padding=(12, 6), font=("Microsoft YaHei UI", 10, "bold"))
    style.map("Accent.TButton",
              background=[("active", "#2563eb"), ("pressed", "#2563eb")],
              foreground=[("active", "#ffffff")])

    # 输入框
    style.configure("TEntry", fieldbackground=COLORS["bg_alt"], foreground=COLORS["fg"],
                    insertcolor=COLORS["fg"], bordercolor=COLORS["border"])
    style.configure("TCombobox", fieldbackground=COLORS["bg_alt"], foreground=COLORS["fg"],
                    background=COLORS["bg_alt"], arrowcolor=COLORS["fg_dim"])

    # Notebook
    style.configure("TNotebook", background=COLORS["bg"], borderwidth=0)
    style.configure("TNotebook.Tab",
                    background=COLORS["bg"], foreground=COLORS["fg_dim"],
                    padding=(16, 8), borderwidth=0,
                    font=("Microsoft YaHei UI", 10))
    style.map("TNotebook.Tab",
              background=[("selected", COLORS["accent"])],
              foreground=[("selected", "#ffffff")])

    # Scrollbar
    style.configure("Vertical.TScrollbar",
                    background=COLORS["bg_alt"], troughcolor=COLORS["bg"],
                    bordercolor=COLORS["bg"], arrowcolor=COLORS["fg_dim"])
    return style


def setup_matplotlib_fonts() -> None:
    """配置 matplotlib 中文字体与负号显示。"""
    import matplotlib
    matplotlib.rcParams["font.sans-serif"] = [
        "Microsoft YaHei", "SimHei", "Arial Unicode MS", "DejaVu Sans"
    ]
    matplotlib.rcParams["axes.unicode_minus"] = False
    matplotlib.rcParams["figure.facecolor"] = COLORS["bg_panel"]
    matplotlib.rcParams["axes.facecolor"] = COLORS["bg_panel"]
    matplotlib.rcParams["axes.edgecolor"] = COLORS["border"]
    matplotlib.rcParams["axes.labelcolor"] = COLORS["fg_dim"]
    matplotlib.rcParams["xtick.color"] = COLORS["fg_dim"]
    matplotlib.rcParams["ytick.color"] = COLORS["fg_dim"]
    matplotlib.rcParams["text.color"] = COLORS["fg"]
    matplotlib.rcParams["grid.color"] = COLORS["border"]
    matplotlib.rcParams["grid.alpha"] = 0.7
