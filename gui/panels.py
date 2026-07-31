"""各数据维度的可视化面板。

每个面板接收一个 `CitySnapshot`，渲染对应的指标卡片与 matplotlib 图表。
所有面板继承 `BasePanel`，由主窗口在 Notebook 中托管。
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Any

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from core.models import CitySnapshot, DataType
from .theme import COLORS


# ======================================================================
# 通用辅助
# ======================================================================

def make_metric_card(
    parent: tk.Widget, label: str, value: str, sub: str = "",
    accent: str = COLORS["accent"],
) -> ttk.Frame:
    """创建一张「指标卡」：标题 + 大数值 + 副信息。"""
    card = ttk.Frame(parent, style="Card.TFrame", padding=(14, 10))
    lbl = ttk.Label(card, text=label, style="Dim.TLabel",
                    font=("Microsoft YaHei UI", 9))
    val = ttk.Label(card, text=value, style="Metric.TLabel", foreground=accent)
    sub_lbl = ttk.Label(card, text=sub, style="Dim.TLabel",
                        font=("Microsoft YaHei UI", 9))
    lbl.pack(anchor="w")
    val.pack(anchor="w", pady=(2, 0))
    sub_lbl.pack(anchor="w")
    return card


def source_tag(parent: tk.Widget, source: str) -> ttk.Label:
    """数据来源标记：real 绿 / demo 橙。"""
    color = {"real": COLORS["accent_2"],
             "demo": COLORS["warning"]}.get(source, COLORS["fg_dim"])
    text = {"real": "● 实时抓取",
            "demo": "● 建模数据"}.get(source, source)
    return ttk.Label(parent, text=text, foreground=color,
                     style="Dim.TLabel", font=("Microsoft YaHei UI", 9))


# ======================================================================
# 基类
# ======================================================================

class BasePanel:
    """面板基类：管理 matplotlib Figure / Canvas 与刷新逻辑。"""

    data_type: DataType = DataType.WEATHER
    _refresh_callback = None

    def __init__(self, parent: tk.Widget) -> None:
        self.frame = ttk.Frame(parent)
        self._fig: Figure | None = None
        self._canvas: FigureCanvasTkAgg | None = None
        self._build()

    def set_refresh_callback(self, cb) -> None:
        self._refresh_callback = cb

    # ------------------------------------------------------------------ layout
    def _build(self) -> None:
        """顶部指标区 + 下方图表区。子类可覆盖。"""
        self.top = ttk.Frame(self.frame)
        self.top.pack(fill="x", padx=16, pady=(10, 6))
        self._make_refresh_btn()
        self.chart_wrap = ttk.Frame(self.frame)
        self.chart_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self._make_figure(figsize=(7, 4.2))

    def _make_refresh_btn(self) -> None:
        """在指标卡行右侧创建「刷新本模块」按钮（_clear_top 会保留此按钮）。"""
        btn = ttk.Button(self.top, text="刷新", style="Accent.TButton",
                         command=self._on_refresh)
        btn.pack(side="right")

    def _on_refresh(self) -> None:
        if self._refresh_callback:
            self._refresh_callback()

    def _make_figure(self, figsize: tuple[float, float] = (7, 4)) -> None:
        self._fig = Figure(figsize=figsize, dpi=100)
        self._canvas = FigureCanvasTkAgg(self._fig, master=self.chart_wrap)
        self._canvas.get_tk_widget().pack(fill="both", expand=True)

    def _clear_top(self) -> None:
        """清空指标卡区域，但保留「刷新本模块」按钮。"""
        for w in self.top.winfo_children():
            if w.winfo_class() == "TButton":
                continue
            w.destroy()

    def _clear_axes(self) -> None:
        if self._fig is None:
            return
        self._fig.clear()

    def _draw(self) -> None:
        if self._canvas is not None:
            self._canvas.draw_idle()

    # ------------------------------------------------------------------ public
    def update(self, snapshot: CitySnapshot) -> None:
        self._clear_top()
        self._clear_axes()
        self._render(snapshot)
        self._draw()

    def show_loading(self, city: str = "") -> None:
        """切换城市时先清空旧数据，显示「加载中」占位，避免旧数据停留。"""
        self._clear_top()
        self._clear_axes()
        hint = f"正在加载{city}数据…" if city else "正在加载数据…"
        ttk.Label(self.top, text=hint, style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 11)).pack(anchor="w", pady=20)
        self._draw()

    def _render(self, snapshot: CitySnapshot) -> None:
        raise NotImplementedError


# ======================================================================
# 1. 天气与 AQI
# ======================================================================

class WeatherPanel(BasePanel):
    data_type = DataType.WEATHER

    def _build(self) -> None:
        # 覆盖基类默认 figsize：(9, 5) 适配左折线 + 右表格的横向布局
        self.top = ttk.Frame(self.frame)
        self.top.pack(fill="x", padx=16, pady=(10, 6))
        self._make_refresh_btn()
        self.chart_wrap = ttk.Frame(self.frame)
        self.chart_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self._make_figure(figsize=(9, 5))

    def _render(self, s: CitySnapshot) -> None:
        p = s.payload
        cur = p.get("current", {})
        aqi = p.get("aqi", {})
        forecast = p.get("forecast", [])

        # 顶部：当前天气 + AQI 卡
        temp = cur.get("temp", "—")
        cond = cur.get("condition", "—")
        hum = cur.get("humidity", "—")
        wind = cur.get("wind", "—")
        aqi_val = aqi.get("value", "—")
        aqi_lvl = aqi.get("level", "—")

        big = make_metric_card(self.top, "当前气温", f"{temp}°C",
                               f"{cond} · 湿度 {hum}% · {wind}",
                               accent=COLORS["accent"])
        big.pack(side="left", padx=(0, 10))
        aqi_card = make_metric_card(self.top, "空气质量 AQI",
                                    f"{aqi_val}", aqi_lvl,
                                    accent=_aqi_color(aqi_val))
        aqi_card.pack(side="left", padx=(0, 10))
        src_tag = source_tag(self.top, s.source)
        src_tag.pack(side="left")
        ttk.Label(self.top, text=f"更新：{s.timestamp}", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left", padx=10)

        # 图表：未来 7 天天气预报（左折线 + 右天气状况表）
        if not forecast:
            return
        # 使用 gridspec 左右分区：左侧折线图占 2 份，右侧天气表占 1 份
        from matplotlib import gridspec
        gs = gridspec.GridSpec(1, 2, width_ratios=[2, 1], wspace=0.05)
        ax = self._fig.add_subplot(gs[0])
        tbl_ax = self._fig.add_subplot(gs[1])

        days = [f["date"] for f in forecast]
        highs = [f.get("high", 0) for f in forecast]
        lows = [f.get("low", 0) for f in forecast]
        x = list(range(len(days)))

        # —— 左侧：高低温折线图 ——
        ax.plot(x, highs, color=COLORS["danger"], linewidth=2.2,
                marker="o", markersize=7, markerfacecolor=COLORS["danger"],
                markeredgecolor="white", markeredgewidth=1.2, label="最高温")
        ax.plot(x, lows, color=COLORS["accent"], linewidth=2.2,
                marker="o", markersize=7, markerfacecolor=COLORS["accent"],
                markeredgecolor="white", markeredgewidth=1.2, label="最低温")
        # 高低温区间填充
        ax.fill_between(x, highs, lows, color=COLORS["accent"], alpha=0.08)
        # 数据点标注
        for i, (h, l) in enumerate(zip(highs, lows)):
            ax.text(i, h + 0.8, f"{h}°", ha="center", va="bottom",
                    fontsize=9, color=COLORS["danger"], fontweight="bold")
            ax.text(i, l - 0.8, f"{l}°", ha="center", va="top",
                    fontsize=9, color=COLORS["accent"], fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(days, fontsize=9)
        ax.set_ylabel("温度 (°C)")
        ax.set_title("未来 7 天天气预报", color=COLORS["fg"], pad=10)
        # y 轴留余量，避免标注被裁剪
        ax.set_ylim(min(lows) - 4, max(highs) + 4)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.10),
                  ncol=2, frameon=False, labelcolor=COLORS["fg"])
        ax.grid(True, axis="y", alpha=0.3)

        # —— 右侧：每日天气状况表格（只保留日期/天气，温度已在图上）——
        col_labels = ["日期", "天气"]
        cell_text = []
        for f in forecast:
            cell_text.append([
                f.get("date", ""),
                f.get("day", "—") or "—",
            ])
        tbl_ax.set_axis_off()
        table = tbl_ax.table(
            cellText=cell_text,
            colLabels=col_labels,
            loc="upper center",
            cellLoc="center",
        )
        table.auto_set_font_size(False)
        table.set_fontsize(9)
        table.scale(1, 1.4)
        # 表格样式：表头深色背景 + 白字，单元格交替底色
        header_bg = COLORS["accent"]
        row_alt_bg = COLORS["bg"]   # 浅灰蓝，在白色画布上可见
        for (r, c), cell in table.get_celld().items():
            cell.set_edgecolor(COLORS["border"])
            cell.set_linewidth(0.6)
            if r == 0:  # 表头
                cell.set_facecolor(header_bg)
                cell.set_text_props(color="white", fontweight="bold")
            else:
                # 偶数行浅底色，提升可读性
                if r % 2 == 0:
                    cell.set_facecolor(row_alt_bg)
                else:
                    cell.set_facecolor("white")
                cell.set_text_props(color=COLORS["fg"])

        # 手动调整边距（tight_layout 不兼容含 table 的 GridSpec）
        self._fig.subplots_adjust(left=0.08, right=0.97, top=0.90, bottom=0.10,
                                  wspace=0.05)


def _aqi_color(v: Any) -> str:
    try:
        v = int(v)
    except (TypeError, ValueError):
        return COLORS["fg_dim"]
    if v <= 50:   return COLORS["accent_2"]
    if v <= 100:  return COLORS["accent"]
    if v <= 150:  return COLORS["warning"]
    return COLORS["danger"]


# ======================================================================
# 2. 经济产业
# ======================================================================

class EconomyPanel(BasePanel):
    data_type = DataType.ECONOMY

    def _render(self, s: CitySnapshot) -> None:
        p = s.payload
        gdp = p.get("gdp_yi", 0)
        growth = p.get("gdp_growth_rate", 0)
        structure = p.get("structure", {})
        per_capita = p.get("gdp_per_capita", 0)
        trend = p.get("trend", [])

        # 顶部指标卡
        c1 = make_metric_card(self.top, "GDP 总量", f"{gdp:,.0f}", "亿元",
                              accent=COLORS["accent"])
        c1.pack(side="left", padx=(0, 10))
        growth_color = COLORS["accent_2"] if growth > 0 else COLORS["danger"]
        c2 = make_metric_card(self.top, "GDP 增速", f"{growth:+.2f}%", "同比",
                              accent=growth_color)
        c2.pack(side="left", padx=(0, 10))
        c3 = make_metric_card(self.top, "人均 GDP", f"{per_capita:,}", "元",
                              accent=COLORS["warning"])
        c3.pack(side="left", padx=(0, 10))
        source_tag(self.top, s.source).pack(side="left")
        ttk.Label(self.top, text=f"更新：{s.timestamp}", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left", padx=10)

        if not trend:
            return
        # 左：近 5 年 GDP 趋势柱状图；右：三次产业结构饼图
        ax1 = self._fig.add_subplot(121)
        ax2 = self._fig.add_subplot(122)

        years = [str(t["year"]) for t in trend]
        gdps = [t["gdp"] for t in trend]
        bars = ax1.bar(years, gdps, color=COLORS["accent"], alpha=0.85, width=0.6)
        if bars:
            bars[-1].set_color(COLORS["warning"])
        ax1.set_ylabel("GDP (亿元)")
        ax1.set_title("近 5 年 GDP 变化趋势", color=COLORS["fg"], pad=10)
        ax1.grid(True, axis="y", alpha=0.3)
        ax1.tick_params(axis="x", labelsize=9)
        for b, v in zip(bars, gdps):
            ax1.text(b.get_x() + b.get_width() / 2, v, f"{v:,.0f}",
                     ha="center", va="bottom", fontsize=8, color=COLORS["fg_dim"])

        if structure:
            labels = list(structure.keys())
            sizes = list(structure.values())
            colors = [COLORS["accent_2"], COLORS["accent"], COLORS["warning"]]
            _, _, autotexts = ax2.pie(
                sizes, labels=labels, colors=colors, autopct="%1.1f%%",
                startangle=90, textprops={"color": COLORS["fg"], "fontsize": 10},
                wedgeprops={"edgecolor": COLORS["bg_panel"], "linewidth": 1.5})
            for at in autotexts:
                at.set_color("#ffffff")
                at.set_fontweight("bold")
            ax2.set_title("三次产业结构占比", color=COLORS["fg"], pad=10)


# ======================================================================
# 3. 能源消耗
# ======================================================================

class EnergyPanel(BasePanel):
    data_type = DataType.ENERGY

    def _build(self) -> None:
        # 覆盖基类：用可滚动 Canvas 容纳较高的 Figure（2x2 图表）
        self.top = ttk.Frame(self.frame)
        self.top.pack(fill="x", padx=16, pady=(10, 6))
        self._make_refresh_btn()

        scroll_area = ttk.Frame(self.frame)
        scroll_area.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self._scroll_canvas = tk.Canvas(scroll_area, highlightthickness=0,
                                        bg=COLORS["bg"])
        sb = ttk.Scrollbar(scroll_area, orient="vertical",
                           command=self._scroll_canvas.yview)
        self._scroll_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._scroll_canvas.pack(side="left", fill="both", expand=True)
        # 内层 Frame 放置 matplotlib Canvas
        self.chart_wrap = ttk.Frame(self._scroll_canvas)
        self._chart_window = self._scroll_canvas.create_window(
            (0, 0), window=self.chart_wrap, anchor="nw"
        )
        # 监听内层 Frame 大小，更新滚动区域
        self.chart_wrap.bind(
            "<Configure>",
            lambda e: self._scroll_canvas.configure(
                scrollregion=self._scroll_canvas.bbox("all")
            )
        )
        # 监听 Canvas 宽度，让内层 Frame 跟随等宽
        self._scroll_canvas.bind(
            "<Configure>",
            lambda e: self._scroll_canvas.itemconfig(
                self._chart_window, width=e.width
            )
        )
        # 鼠标滚轮：用 Enter/Leave 管理激活，避免多面板 bind_all 互相覆盖
        # 鼠标进入本面板时绑定 bind_all，离开时解绑
        self._on_wheel = lambda e: self._scroll_canvas.yview_scroll(
            int(-1 * (e.delta / 120)), "units")
        self._scroll_canvas.bind("<MouseWheel>", self._on_wheel)
        # Figure 高度增大以容纳 2 行图表
        self._make_figure(figsize=(8, 7.2))
        # matplotlib Canvas 会拦截滚轮事件，需单独绑定
        if self._canvas is not None:
            self._canvas.get_tk_widget().bind("<MouseWheel>", self._on_wheel)
        # 进入/离开面板时接管/释放全局滚轮
        self.frame.bind("<Enter>", self._on_enter)
        self.frame.bind("<Leave>", self._on_leave)

    def _on_enter(self, _e) -> None:
        self._scroll_canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _on_leave(self, _e) -> None:
        self._scroll_canvas.unbind_all("<MouseWheel>")

    def _render(self, s: CitySnapshot) -> None:
        p = s.payload
        per_cap = p.get("monthly_kwh_per_capita", 0)
        total = p.get("total_kwh_wan", 0)
        structure = p.get("structure", {})
        trend = p.get("trend", [])
        prices = p.get("prices", {})

        c1 = make_metric_card(self.top, "月人均用电", f"{per_cap}", "kWh",
                              accent=COLORS["warning"])
        c1.pack(side="left", padx=(0, 10))
        c2 = make_metric_card(self.top, "月总用电量", f"{total:,}", "万千瓦时",
                              accent=COLORS["accent"])
        c2.pack(side="left", padx=(0, 10))
        source_tag(self.top, s.source).pack(side="left")
        ttk.Label(self.top, text=f"更新：{s.timestamp}", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left", padx=10)

        if not trend:
            return
        # 2x2 布局：上行用电趋势+结构，下行水价+电价
        from matplotlib import gridspec
        gs = gridspec.GridSpec(2, 2, hspace=0.30, wspace=0.28)
        ax1 = self._fig.add_subplot(gs[0, 0])
        ax2 = self._fig.add_subplot(gs[0, 1])
        ax3 = self._fig.add_subplot(gs[1, 0])
        ax4 = self._fig.add_subplot(gs[1, 1])

        # —— 上左：12 月用电柱状图 ——
        months = [t["month"].split("-")[-1] for t in trend]
        kwh = [t["kwh"] for t in trend]
        bars = ax1.bar(months, kwh, color=COLORS["accent"], alpha=0.85)
        if bars:
            bars[-1].set_color(COLORS["warning"])
        ax1.set_ylabel("用电量 (万千瓦时)")
        ax1.set_title("近 12 月用电量趋势", color=COLORS["fg"], pad=8)
        ax1.grid(True, axis="y", alpha=0.3)
        ax1.tick_params(axis="x", labelsize=8)

        # —— 上右：用电结构饼图 ——
        if structure:
            labels = list(structure.keys())
            sizes = list(structure.values())
            colors = COLORS["series"][:len(labels)]
            _, _, autotexts = ax2.pie(
                sizes, labels=labels, colors=colors, autopct="%1.0f%%",
                startangle=90, textprops={"color": COLORS["fg"], "fontsize": 9},
                wedgeprops={"edgecolor": COLORS["bg_panel"], "linewidth": 1.5})
            for at in autotexts:
                at.set_color("#ffffff")
                at.set_fontweight("bold")
            ax2.set_title("用电结构占比", color=COLORS["fg"], pad=8)

        # —— 下左：水价对比 ——
        water = prices.get("water", {})
        if water:
            cats = ["居民", "工业", "商业"]
            vals = [water.get(c, 0) for c in cats]
            colors_w = [COLORS["accent"], COLORS["warning"], COLORS["danger"]]
            bars3 = ax3.bar(cats, vals, color=colors_w, alpha=0.85, width=0.5)
            for bar, v in zip(bars3, vals):
                ax3.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                         f"{v:.2f}", ha="center", va="bottom", fontsize=9,
                         color=COLORS["fg"])
            ax3.set_ylabel("价格 (元/吨)")
            ax3.set_title("各类用水单价", color=COLORS["fg"], pad=8)
            ax3.grid(True, axis="y", alpha=0.3)
            ax3.set_ylim(0, max(vals) * 1.25 if vals else 1)

        # —— 下右：电价对比 ——
        elec = prices.get("electricity", {})
        if elec:
            cats = ["居民", "工业", "商业"]
            vals = [elec.get(c, 0) for c in cats]
            colors_e = [COLORS["accent"], COLORS["warning"], COLORS["danger"]]
            bars4 = ax4.bar(cats, vals, color=colors_e, alpha=0.85, width=0.5)
            for bar, v in zip(bars4, vals):
                ax4.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                         f"{v:.3f}", ha="center", va="bottom", fontsize=9,
                         color=COLORS["fg"])
            ax4.set_ylabel("价格 (元/度)")
            ax4.set_title("各类用电单价", color=COLORS["fg"], pad=8)
            ax4.grid(True, axis="y", alpha=0.3)
            ax4.set_ylim(0, max(vals) * 1.25 if vals else 1)


# ======================================================================
# 4. 新闻热点
# ======================================================================

class NewsPanel(BasePanel):
    data_type = DataType.NEWS

    def _build(self) -> None:
        # 顶部元信息行（含刷新按钮）+ 下方卡片式列表
        # self.top 同时作为 meta 容器：左侧放来源/时间/条数，右侧放刷新按钮
        # _clear_top 会跳过 TButton，渲染时只清空元信息、保留按钮
        self.top = ttk.Frame(self.frame)
        self.top.pack(fill="x", padx=16, pady=(10, 6))
        self.meta = self.top
        self._make_refresh_btn()

        # 滚动容器：tk.Canvas + 内层 Frame 实现可滚动卡片列表
        # 注意：不使用 self._canvas（基类保留给 matplotlib FigureCanvas），用 _scroll_canvas
        list_wrap = ttk.Frame(self.frame)
        list_wrap.pack(fill="both", expand=True, padx=16, pady=(4, 10))
        ttk.Label(list_wrap, text="热点资讯", style="H2.TLabel").pack(anchor="w")

        scroll_area = ttk.Frame(list_wrap)
        scroll_area.pack(fill="both", expand=True, pady=(4, 0))
        self._scroll_canvas = tk.Canvas(scroll_area, highlightthickness=0,
                                        bg=COLORS["bg"])
        sb = ttk.Scrollbar(scroll_area, orient="vertical",
                           command=self._scroll_canvas.yview)
        self._scroll_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self._scroll_canvas.pack(side="left", fill="both", expand=True)
        # 卡片容器 Frame（放在 Canvas 内）
        self._list_frame = ttk.Frame(self._scroll_canvas)
        self._list_window = self._scroll_canvas.create_window(
            (0, 0), window=self._list_frame, anchor="nw"
        )
        # 监听内层 Frame 大小变化，更新 Canvas 滚动区域
        self._list_frame.bind(
            "<Configure>",
            lambda e: self._scroll_canvas.configure(
                scrollregion=self._scroll_canvas.bbox("all")
            )
        )
        # 监听 Canvas 宽度变化，让内层 Frame 跟随等宽（卡片才能正确换行）
        self._scroll_canvas.bind(
            "<Configure>",
            lambda e: self._scroll_canvas.itemconfig(
                self._list_window, width=e.width
            )
        )
        # 鼠标滚轮：用 Enter/Leave 管理激活，避免与 EnergyPanel 的 bind_all 冲突
        self._on_wheel = lambda e: self._scroll_canvas.yview_scroll(
            int(-1 * (e.delta / 120)), "units")
        self._scroll_canvas.bind("<MouseWheel>", self._on_wheel)
        self.frame.bind("<Enter>", self._on_enter)
        self.frame.bind("<Leave>", self._on_leave)
        # NewsPanel 不使用 matplotlib，显式置空
        self._fig = None
        self._canvas = None

    def _on_enter(self, _e) -> None:
        self._scroll_canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _on_leave(self, _e) -> None:
        self._scroll_canvas.unbind_all("<MouseWheel>")

    def _draw(self) -> None:
        # 覆盖基类：NewsPanel 无 matplotlib 图表，无需 draw_idle
        pass

    def show_loading(self, city: str = "") -> None:
        """切换城市时清空旧卡片列表，显示「加载中」。"""
        # 清空顶部元信息（保留刷新按钮）
        self._clear_top()
        # 清空旧新闻卡片
        for w in self._list_frame.winfo_children():
            w.destroy()
        hint = f"正在加载{city}新闻热点…" if city else "正在加载新闻热点…"
        ttk.Label(self._list_frame, text=hint, style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 11)).pack(anchor="w", pady=20)

    def _open_url(self, url: str) -> None:
        if url:
            import webbrowser
            webbrowser.open(url)

    def _render(self, s: CitySnapshot) -> None:
        p = s.payload
        hotspots = p.get("hotspots", [])

        # 顶部元信息（保留刷新按钮）
        self._clear_top()
        source_tag(self.meta, s.source).pack(side="left")
        ttk.Label(self.meta, text=f"更新：{s.timestamp}", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left", padx=10)
        ttk.Label(self.meta, text=f"共 {len(hotspots)} 条", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left")

        # 清空旧卡片
        for w in self._list_frame.winfo_children():
            w.destroy()

        for h in hotspots:
            self._make_card(h)

    def _make_card(self, h: dict) -> None:
        """构建单条新闻卡片：标题（加粗、点击可打开原文）+ 摘要（自动换行）+ 来源/时间。"""
        url = h.get("url", "")
        title = h.get("title", "")
        summary = h.get("summary", "")
        source = h.get("source", "")
        time_str = h.get("time", "")

        # 卡片外框：浅色背景 + 细边框，与列表背景区分
        card = tk.Frame(self._list_frame, bg=COLORS["bg_alt"],
                        highlightbackground=COLORS["border"],
                        highlightthickness=1, bd=0)
        card.pack(fill="x", padx=(0, 6), pady=(0, 8))

        # 标题：加粗，可点击打开原文（有 url 时显示手型光标提示）
        title_lbl = tk.Label(
            card, text=title, justify="left",
            anchor="w", bg=COLORS["bg_alt"], fg=COLORS["fg"],
            font=("Microsoft YaHei UI", 11, "bold"),
            cursor="hand2" if url else "",
        )
        title_lbl.pack(fill="x", padx=12, pady=(10, 4))
        if url:
            title_lbl.bind("<Button-1>", lambda e, u=url: self._open_url(u))

        # 摘要：自动换行完整显示，颜色稍暗
        sum_lbl = None
        if summary and summary != title:
            sum_lbl = tk.Label(
                card, text=summary, justify="left",
                anchor="w", bg=COLORS["bg_alt"], fg=COLORS["fg_dim"],
                font=("Microsoft YaHei UI", 10),
            )
            sum_lbl.pack(fill="x", padx=12, pady=(0, 6))

        # 底部：来源 + 时间
        meta = tk.Frame(card, bg=COLORS["bg_alt"])
        meta.pack(fill="x", padx=12, pady=(0, 8))
        tk.Label(meta, text=source, bg=COLORS["bg_alt"],
                 fg=COLORS["accent"], font=("Microsoft YaHei UI", 9)).pack(side="left")
        tk.Label(meta, text=time_str, bg=COLORS["bg_alt"],
                 fg=COLORS["fg_dim"],
                 font=("Microsoft YaHei UI", 9)).pack(side="left", padx=(10, 0))

        # 关键：标签的 wraplength=0 不换行，需在卡片宽度确定后动态设置。
        # 监听 card 的 <Configure> 事件，按其宽度减去左右 padding(12*2=24) 更新 wraplength。
        PAD_X = 24
        labels = [title_lbl] + ([sum_lbl] if sum_lbl else [])
        card.bind(
            "<Configure>",
            lambda e, lbls=labels, pad=PAD_X: [
                lb.configure(wraplength=max(10, e.width - pad)) for lb in lbls
            ]
        )


# ======================================================================
# 5. 房价趋势
# ======================================================================

class HousingPanel(BasePanel):
    data_type = DataType.HOUSING

    def _render(self, s: CitySnapshot) -> None:
        p = s.payload
        price = p.get("avg_price", 0)
        mom = p.get("mom_change", 0)
        yoy = p.get("yoy_change", 0)
        trend = p.get("trend", [])

        c1 = make_metric_card(self.top, "当月均价", f"{price:,}", "元/㎡",
                              accent=COLORS["accent"])
        c1.pack(side="left", padx=(0, 10))
        mom_color = COLORS["danger"] if mom > 0 else COLORS["accent_2"]
        c2 = make_metric_card(self.top, "环比", f"{mom:+.2f}%", "较上月",
                              accent=mom_color)
        c2.pack(side="left", padx=(0, 10))
        yoy_color = COLORS["danger"] if yoy > 0 else COLORS["accent_2"]
        c3 = make_metric_card(self.top, "同比", f"{yoy:+.2f}%", "较去年同期",
                              accent=yoy_color)
        c3.pack(side="left", padx=(0, 10))
        source_tag(self.top, s.source).pack(side="left")
        ttk.Label(self.top, text=f"更新：{s.timestamp}", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left", padx=10)

        if not trend:
            return
        ax = self._fig.add_subplot(111)
        months = [t["month"].split("-")[-1] for t in trend]
        prices = [t["price"] for t in trend]
        ax.plot(months, prices, color=COLORS["accent"], linewidth=2.5,
                marker="o", markersize=6, markerfacecolor=COLORS["warning"])
        ax.fill_between(range(len(months)), prices, min(prices) * 0.95,
                        color=COLORS["accent"], alpha=0.18)
        ax.set_ylabel("均价 (元/㎡)")
        ax.set_xlabel("月份")
        ax.set_title("近 12 月房价走势", color=COLORS["fg"], pad=10)
        ax.grid(True, axis="y", alpha=0.3)
        # 标注首末值
        ax.annotate(f"{prices[0]}", (0, prices[0]), textcoords="offset points",
                    xytext=(0, 10), ha="center", fontsize=9, color=COLORS["fg_dim"])
        ax.annotate(f"{prices[-1]}", (len(prices) - 1, prices[-1]),
                    textcoords="offset points", xytext=(0, 10), ha="center",
                    fontsize=10, color=COLORS["warning"], fontweight="bold")


# ======================================================================
# 6. 人口变化
# ======================================================================

class PopulationPanel(BasePanel):
    data_type = DataType.POPULATION

    def _render(self, s: CitySnapshot) -> None:
        p = s.payload
        total = p.get("total_wan", 0)
        nat = p.get("natural_growth_rate", 0)
        mech = p.get("mechanical_growth_rate", 0)
        trend = p.get("trend", [])
        age = p.get("age_structure", {})

        c1 = make_metric_card(self.top, "常住人口", f"{total:.1f}", "万人",
                              accent=COLORS["accent"])
        c1.pack(side="left", padx=(0, 10))
        c2 = make_metric_card(self.top, "自然增长率", f"{nat:+.2f}‰", "出生-死亡",
                              accent=COLORS["accent_2"] if nat > 0 else COLORS["danger"])
        c2.pack(side="left", padx=(0, 10))
        mech_color = COLORS["accent_2"] if mech > 0 else COLORS["danger"]
        c3 = make_metric_card(self.top, "机械增长率", f"{mech:+.2f}‰",
                              "净流入(+)/流出(-)", accent=mech_color)
        c3.pack(side="left", padx=(0, 10))
        source_tag(self.top, s.source).pack(side="left")
        ttk.Label(self.top, text=f"更新：{s.timestamp}", style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)).pack(side="left", padx=10)

        if not trend:
            return
        ax1 = self._fig.add_subplot(121)
        ax2 = self._fig.add_subplot(122)

        years = [str(t["year"]) for t in trend]
        pops = [t["pop"] for t in trend]
        bars = ax1.bar(years, pops, color=COLORS["accent"], alpha=0.85, width=0.6)
        if bars:
            bars[-1].set_color(COLORS["warning"])
        ax1.set_ylabel("常住人口 (万人)")
        ax1.set_title("近年常住人口变化", color=COLORS["fg"], pad=10)
        ax1.grid(True, axis="y", alpha=0.3)
        ax1.tick_params(axis="x", labelsize=9)
        for b, v in zip(bars, pops):
            ax1.text(b.get_x() + b.get_width() / 2, v, f"{v:.0f}",
                     ha="center", va="bottom", fontsize=8, color=COLORS["fg_dim"])

        if age:
            labels = list(age.keys())
            sizes = list(age.values())
            colors = [COLORS["accent_2"], COLORS["accent"], COLORS["warning"]]
            _, _, autotexts = ax2.pie(
                sizes, labels=labels, colors=colors, autopct="%1.0f%%",
                startangle=90, textprops={"color": COLORS["fg"], "fontsize": 10},
                wedgeprops={"edgecolor": COLORS["bg_panel"], "linewidth": 1.5})
            for at in autotexts:
                at.set_color("#ffffff")
                at.set_fontweight("bold")
            ax2.set_title("年龄结构占比", color=COLORS["fg"], pad=10)


# ======================================================================
# 跨城对比面板
# ======================================================================

class ComparePanel(BasePanel):
    """跨城对比：对当前选中的维度，对比全部 21 市的关键指标。"""

    def _build(self) -> None:
        self.top = ttk.Frame(self.frame)
        self.top.pack(fill="x", padx=16, pady=(10, 6))
        ttk.Label(self.top, text="对比维度：", style="Dim.TLabel").pack(side="left")
        self.dim_combo = ttk.Combobox(self.top, state="readonly", width=14,
                                      values=[d.label for d in DataType])
        self.dim_combo.current(0)
        # 切换维度即触发刷新对比
        self.dim_combo.bind("<<ComboboxSelected>>",
                            lambda _e: self._on_refresh())
        self.dim_combo.pack(side="left", padx=(4, 12))
        self.btn = ttk.Button(self.top, text="刷新对比", style="Accent.TButton",
                              command=self._on_refresh)
        self.btn.pack(side="left")
        self.status = ttk.Label(self.top, text="", style="Dim.TLabel")
        self.status.pack(side="left", padx=12)
        self.chart_wrap = ttk.Frame(self.frame)
        self.chart_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 10))
        self._make_figure(figsize=(9, 5))

    def show_loading(self, city: str = "") -> None:
        """对比面板加载占位：保留顶部控件，仅在图表区显示提示。"""
        self._clear_axes()
        ax = self._fig.add_subplot(111)
        ax.text(0.5, 0.5, "正在加载数据…", ha="center", va="center",
                transform=ax.transAxes, color=COLORS["fg_dim"], fontsize=14)
        ax.set_axis_off()
        self._draw()
        self.status.configure(text="正在加载数据…")

    def update_compare(self, data_type: DataType,
                       snapshots: dict[str, CitySnapshot]) -> None:
        self._clear_axes()
        ax = self._fig.add_subplot(111)

        cities = list(snapshots.keys())
        # 按指标排序后绘图
        pairs = []
        for c in cities:
            snap = snapshots[c]
            val = _compare_metric(data_type, snap.payload)
            if val is not None:
                pairs.append((c, val))
        pairs.sort(key=lambda x: x[1], reverse=True)

        if not pairs:
            ax.text(0.5, 0.5, "无可对比数据", ha="center", va="center",
                    transform=ax.transAxes, color=COLORS["fg_dim"], fontsize=14)
            self._draw()
            return

        names = [p[0] for p in pairs]
        values = [p[1] for p in pairs]
        colors = [_compare_color(data_type, v) for v in values]
        bars = ax.barh(names, values, color=colors, alpha=0.9)
        ax.set_title(f"广东省各市 · {data_type.label} 对比",
                     color=COLORS["fg"], pad=10)
        ax.invert_yaxis()
        ax.grid(True, axis="x", alpha=0.3)
        ax.tick_params(axis="y", labelsize=10)
        for b, v in zip(bars, values):
            ax.text(v, b.get_y() + b.get_height() / 2, f" {v}",
                    va="center", fontsize=8, color=COLORS["fg"])
        self._draw()
        self.status.configure(text=f"共 {len(pairs)} 市 · 更新于 {CitySnapshot.now_iso()}")


def _compare_metric(dt: DataType, p: dict) -> float | None:
    """从某维度 payload 中提取用于对比的单值指标。"""
    if dt == DataType.WEATHER:
        try: return float(p["aqi"]["value"])
        except (KeyError, TypeError, ValueError): return None
    if dt == DataType.ECONOMY:
        return p.get("gdp_yi")
    if dt == DataType.ENERGY:
        return p.get("total_kwh_wan")
    if dt == DataType.HOUSING:
        return p.get("avg_price")
    if dt == DataType.POPULATION:
        return p.get("total_wan")
    if dt == DataType.NEWS:
        return float(len(p.get("hotspots", [])))
    return None


def _compare_color(dt: DataType, v: float) -> str:
    if dt == DataType.WEATHER:   return _aqi_color(v)
    return COLORS["accent"]


# 工厂：按 data_type 取对应面板类
PANEL_CLASSES = {
    DataType.WEATHER: WeatherPanel,
    DataType.ECONOMY: EconomyPanel,
    DataType.ENERGY: EnergyPanel,
    DataType.NEWS: NewsPanel,
    DataType.HOUSING: HousingPanel,
    DataType.POPULATION: PopulationPanel,
}


# ======================================================================
# 6. 广东省地图首屏（geopandas + matplotlib）
# ======================================================================

class MapPanel:
    """广东省地图首屏：悬停高亮城市，点击进入详情。

    数据源：阿里云 DataV 行政区划 GeoJSON（440000_full = 广东省全境含 21 地市）
    边界文件首次启动时下载到 cache/gd_boundary.json，后续从本地读取。
    """

    # DataV 广东省边界 GeoJSON
    BOUNDARY_URL = "https://geo.datav.aliyun.com/areas_v3/bound/440000_full.json"
    BOUNDARY_FILE = "cache/gd_boundary.json"

    # 配色（与主题柔和配色保持一致）
    COLOR_DEFAULT = "#e0e7ff"     # 默认浅蓝填充（indigo-100，更柔和）
    COLOR_HOVER = "#fbbf24"       # 悬停琥珀（与 warning 一致）
    COLOR_SELECTED = "#3b82f6"    # 已选明蓝（与 accent 一致）
    COLOR_BORDER = "#64748b"      # 描边深灰（变浅，更柔和）

    def __init__(self, parent: tk.Widget) -> None:
        self.frame = ttk.Frame(parent)

        # 顶部提示栏
        self.top = ttk.Frame(self.frame)
        self.top.pack(fill="x", padx=16, pady=(10, 6))
        ttk.Label(self.top, text="广东省城市分布图",
                  style="H2.TLabel").pack(side="left")
        self.hint_lbl = ttk.Label(
            self.top,
            text="  悬停高亮城市 · 点击进入详情",
            style="Dim.TLabel", font=("Microsoft YaHei UI", 10),
        )
        self.hint_lbl.pack(side="left", padx=(12, 0), pady=(4, 0))

        # 地图区
        self.chart_wrap = ttk.Frame(self.frame)
        self.chart_wrap.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        self._fig = Figure(figsize=(9, 6), dpi=100)
        self._canvas = FigureCanvasTkAgg(self._fig, master=self.chart_wrap)
        self._canvas.get_tk_widget().pack(fill="both", expand=True)

        # 状态
        self._gdf = None              # GeoDataFrame
        self._patches = {}            # city_name -> matplotlib Patch
        self._label_artists = {}      # city_name -> Text
        self._hover_city: str | None = None
        self._selected_city: str | None = None
        self._select_callback = None  # 由 App 注册：选中城市回调

        # 绑定鼠标事件
        self._canvas.mpl_connect("motion_notify_event", self._on_move)
        self._canvas.mpl_connect("button_press_event", self._on_click)

        # 后台加载边界数据
        self._ax = self._fig.add_subplot(111)
        self._ax.set_facecolor(COLORS["bg_panel"])
        self._ax.text(0.5, 0.5, "正在加载广东省地图…",
                      ha="center", va="center", transform=self._ax.transAxes,
                      color=COLORS["fg_dim"], fontsize=13)
        self._ax.set_axis_off()
        self._canvas.draw_idle()

        import threading
        t = threading.Thread(target=self._load_boundary, daemon=True)
        t.start()

    # ------------------------------------------------------------------ 回调注册
    def set_select_callback(self, cb) -> None:
        """由 App 注册：点击城市时回调 cb(city_name)。"""
        self._select_callback = cb

    def set_selected(self, city: str) -> None:
        """外部（侧栏选择）同步更新地图已选状态。"""
        self._selected_city = city
        self._refresh_colors()

    # ------------------------------------------------------------------ 数据加载
    def _load_boundary(self) -> None:
        """后台线程：下载/读取 GeoJSON，解析后切回主线程绘制。"""
        import json
        import os

        path = self.BOUNDARY_FILE
        data = None
        # 1. 本地缓存优先
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                data = None

        # 2. 下载
        if data is None:
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                import requests
                req = requests.get(self.BOUNDARY_URL, timeout=15)
                req.raise_for_status()
                data = req.json()
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False)
            except Exception:
                data = None

        if data is None:
            self.frame.after(0, lambda: self._show_error("地图边界下载失败，请检查网络"))
            return

        # 3. geopandas 解析（耗时操作，仍在后台线程）
        try:
            import geopandas as gpd
            gdf = gpd.GeoDataFrame.from_features(data["features"])
            # name 字段去 "市" 后缀，与 CityInfo.name 对齐
            gdf["name"] = gdf["name"].astype(str).str.replace("市", "", regex=False)
            self._gdf = gdf
            self.frame.after(0, self._render_map)
        except Exception as e:
            self.frame.after(0, lambda: self._show_error(f"地图解析失败：{e}"))

    def _show_error(self, msg: str) -> None:
        self._ax.clear()
        self._ax.set_facecolor(COLORS["bg_panel"])
        self._ax.text(0.5, 0.5, msg, ha="center", va="center",
                      transform=self._ax.transAxes,
                      color=COLORS["danger"], fontsize=12)
        self._ax.set_axis_off()
        self._canvas.draw_idle()

    # ------------------------------------------------------------------ 渲染
    def _render_map(self) -> None:
        """主线程：绘制地图。"""
        self._ax.clear()
        self._ax.set_facecolor(COLORS["bg_panel"])
        self._ax.set_aspect("equal")
        self._ax.set_axis_off()

        self._patches.clear()
        self._label_artists.clear()

        gdf = self._gdf
        # 按当前选中状态绘制每个市
        for _, row in gdf.iterrows():
            name = row["name"]
            geom = row.geometry
            if geom is None or geom.is_empty:
                continue
            # 用 PatchCollection 处理 MultiPolygon / Polygon
            color = self._city_color(name)
            patches = []
            if geom.geom_type == "Polygon":
                patches.append(geom)
            elif geom.geom_type == "MultiPolygon":
                patches.extend(list(geom.geoms))

            for poly in patches:
                xs, ys = poly.exterior.xy
                patch = self._ax.fill(
                    xs, ys, facecolor=color, edgecolor=self.COLOR_BORDER,
                    linewidth=0.8, alpha=0.9,
                )[0]
                # 多部件城市只保留首 polygon 作为改色代表（21 市均为单 polygon）
                if name not in self._patches:
                    self._patches[name] = patch

            # 在多边形代表点标注城市名
            try:
                rp = geom.representative_point()
                txt = self._ax.text(
                    rp.x, rp.y, name,
                    ha="center", va="center",
                    fontsize=8, color=COLORS["fg"],
                )
                self._label_artists[name] = txt
            except Exception:
                pass

        self._ax.autoscale_view()
        self._ax.set_title("广东省 21 地级市 · 悬停高亮 / 点击选择",
                           color=COLORS["fg"], pad=12, fontsize=12)
        self._fig.tight_layout()
        self._canvas.draw_idle()

    def _city_color(self, name: str) -> str:
        if name == self._selected_city:
            return self.COLOR_SELECTED
        if name == self._hover_city:
            return self.COLOR_HOVER
        return self.COLOR_DEFAULT

    def _refresh_colors(self) -> None:
        """仅改填充色，避免重建图层，性能更好。"""
        for name, patch in self._patches.items():
            try:
                patch.set_facecolor(self._city_color(name))
            except Exception:
                pass
        # 选中城市标签加粗放大
        for name, txt in self._label_artists.items():
            try:
                if name == self._selected_city:
                    txt.set_fontweight("bold")
                    txt.set_fontsize(10)
                elif name == self._hover_city:
                    txt.set_fontweight("bold")
                    txt.set_fontsize(9)
                else:
                    txt.set_fontweight("normal")
                    txt.set_fontsize(8)
            except Exception:
                pass
        self._canvas.draw_idle()

    # ------------------------------------------------------------------ 鼠标事件
    def _find_city_at(self, x: float, y: float) -> str | None:
        """查找鼠标所在城市（点-多边形包含判断）。"""
        if self._gdf is None or x is None or y is None:
            return None
        from shapely.geometry import Point
        pt = Point(x, y)
        for _, row in self._gdf.iterrows():
            geom = row.geometry
            if geom is not None and not geom.is_empty and geom.contains(pt):
                return row["name"]
        return None

    def _on_move(self, event) -> None:
        if event.inaxes != self._ax or self._gdf is None:
            return
        city = self._find_city_at(event.xdata, event.ydata)
        if city == self._hover_city:
            return
        self._hover_city = city
        if city:
            self.hint_lbl.configure(text=f"  当前悬停：{city} · 点击查看详情")
        else:
            self.hint_lbl.configure(text="  悬停高亮城市 · 点击进入详情")
        self._refresh_colors()

    def _on_click(self, event) -> None:
        if event.inaxes != self._ax or self._gdf is None:
            return
        city = self._find_city_at(event.xdata, event.ydata)
        if city and self._select_callback:
            self._selected_city = city
            self._refresh_colors()
            self._select_callback(city)
