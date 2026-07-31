"""IntelliCity 主应用窗口。

布局
----
┌──────────────────────────────────────────────────────────┐
│  顶栏：标题 + 城市搜索 + 刷新按钮                          │
├────────────┬─────────────────────────────────────────────┤
│  侧栏      │  城市标题区 + 数据来源 / 更新时间             │
│  搜索框    │ ┌─────────────────────────────────────────┐ │
│  城市列表  │ │ Notebook: 6 维度 + 地图 + 跨城对比        │ │
│  (21 市)   │ │   每页：指标卡 + matplotlib 图表         │ │
│            │ │                                          │ │
│  对比维度  │ └─────────────────────────────────────────┘ │
│            │ 状态栏                                       │
└────────────┴─────────────────────────────────────────────┘

数据抓取在后台线程进行，主线程通过 `after()` 更新 UI，避免界面卡顿。
"""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from core.cities import GUANGDONG_CITIES, get_city_by_name
from core.data_manager import DataManager
from core.models import DataType
from .panels import PANEL_CLASSES, ComparePanel, MapPanel
from .robot_window import RobotWindow
from .theme import COLORS, apply_theme, setup_matplotlib_fonts


class App:
    """主应用。"""

    SIDEBAR_WIDTH = 220

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("IntelliCity · 广东省城市态势智能分析工具")
        root.geometry("1200x800")
        root.update_idletasks()
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        x = (sw - 1200) // 2
        y = (sh - 800) // 2
        root.geometry(f"1200x800+{x}+{y}")
        root.minsize(900, 600)
        apply_theme(root)
        setup_matplotlib_fonts()

        self.dm = DataManager()
        self.current_city: str = "广州"
        self._fetch_lock = threading.Lock()
        self._compare_thread: threading.Thread | None = None
        self._compare_loaded: bool = False
        # 当前城市已加载的维度集合（切城市时重置，避免重复抓取）
        self._loaded_dims: set[DataType] = set()

        # 维度 -> 面板实例
        self.panels: dict[DataType, object] = {}
        # 维度标签 -> DataType
        self._dim_labels: dict[str, DataType] = {d.label: d for d in DataType}

        self._build_ui()
        # 启动后加载默认城市
        self.root.after(100, lambda: self.load_city(self.current_city))

    # ================================================================== UI 构建
    def _build_ui(self) -> None:
        # ---- 顶栏 ----
        top = ttk.Frame(self.root, style="Card.TFrame")
        top.pack(fill="x", side="top")
        top.configure(padding=(16, 10))
        ttk.Label(top, text="IntelliCity", style="Title.TLabel").pack(side="left")
        ttk.Label(top, text="广东省城市态势智能分析工具",
                  style="Dim.TLabel",
                  font=("Microsoft YaHei UI", 10)).pack(side="left", padx=(10, 0), pady=(6, 0))
        ttk.Button(top, text="AI 助手", style="Accent.TButton",
                   command=self._on_open_robot).pack(side="right")

        # ---- 主体：侧栏 + 内容 ----
        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True)
        body.rowconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)

        self._build_sidebar(body)
        self._build_content(body)

        # ---- 状态栏 ----
        self.status = ttk.Label(self.root, text="就绪",
                                style="Dim.TLabel",
                                font=("Microsoft YaHei UI", 9),
                                anchor="w", padding=(16, 4))
        self.status.pack(fill="x", side="bottom")

    # ------------------------------------------------------------------ 侧栏
    def _build_sidebar(self, parent: tk.Widget) -> None:
        side = ttk.Frame(parent, style="Sidebar.TFrame", width=self.SIDEBAR_WIDTH)
        side.grid(row=0, column=0, sticky="nsw", padx=(0, 0))
        side.grid_propagate(False)
        side.configure(padding=(12, 12))

        ttk.Label(side, text="城市搜索", style="H2.TLabel",
                  ).pack(anchor="w", pady=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self._on_search)
        search = ttk.Entry(side, textvariable=self.search_var)
        search.pack(fill="x")
        search.bind("<KeyRelease>", lambda _e: self._on_search())

        ttk.Label(side, text=f"广东省 21 市", style="Sidebar.Dim.TLabel",
                  font=("Microsoft YaHei UI", 9)
                  ).pack(anchor="w", pady=(12, 4))

        # 城市列表（Listbox 单选）
        list_wrap = ttk.Frame(side, style="Sidebar.TFrame")
        list_wrap.pack(fill="both", expand=True)
        self.city_list = tk.Listbox(
            list_wrap, bg=COLORS["bg"], fg=COLORS["fg"],
            selectbackground=COLORS["accent"], selectforeground="#ffffff",
            borderwidth=0, highlightthickness=0, activestyle="none",
            font=("Microsoft YaHei UI", 11), exportselection=False,
        )
        sb = ttk.Scrollbar(list_wrap, orient="vertical",
                           command=self.city_list.yview)
        self.city_list.configure(yscrollcommand=sb.set)
        self.city_list.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.city_list.bind("<<ListboxSelect>>", self._on_city_select)
        self._populate_cities("")

        # 操作按钮
        btns = ttk.Frame(side, style="Sidebar.TFrame")
        btns.pack(fill="x", pady=(10, 0))
        ttk.Button(btns, text="刷新当前城市", style="Accent.TButton",
                   command=self._on_refresh_current).pack(fill="x")

        # 当前选中城市信息
        self.city_info_lbl = ttk.Label(side, text="", style="Sidebar.Dim.TLabel",
                                        font=("Microsoft YaHei UI", 9),
                                        justify="left", wraplength=196)
        self.city_info_lbl.pack(anchor="w", pady=(12, 0))

    def _populate_cities(self, keyword: str) -> None:
        self.city_list.delete(0, "end")
        kw = keyword.strip().lower()
        for c in GUANGDONG_CITIES:
            if kw and kw not in c.name and kw not in c.pinyin and kw not in c.region:
                continue
            self.city_list.insert("end", f"  {c.name}")
        # 默认选中当前城市
        for i in range(self.city_list.size()):
            if self.city_list.get(i).strip() == self.current_city:
                self.city_list.selection_set(i)
                self.city_list.activate(i)
                break

    def _on_search(self, *_args) -> None:
        self._populate_cities(self.search_var.get())

    def _on_city_select(self, _evt) -> None:
        sel = self.city_list.curselection()
        if not sel:
            return
        name = self.city_list.get(sel[0]).strip()
        if name == self.current_city:
            return
        self.current_city = name
        self.load_city(name)

    def _update_city_info(self) -> None:
        c = get_city_by_name(self.current_city)
        if c is None:
            return
        info = (f"当前：{c.name}\n区域：{c.region}\n"
                f"七普人口：{c.pop_2020_wan:.1f} 万\n"
                f"2025 GDP：{c.gdp_2025_yi:,.0f} 亿\n"
                f"经纬度：{c.lon:.2f}, {c.lat:.2f}")
        self.city_info_lbl.configure(text=info)

    # ------------------------------------------------------------------ 内容
    def _build_content(self, parent: tk.Widget) -> None:
        content = ttk.Frame(parent)
        content.grid(row=0, column=1, sticky="nsew", padx=(1, 0))
        content.rowconfigure(1, weight=1)
        content.columnconfigure(0, weight=1)

        # 城市标题区
        header = ttk.Frame(content, padding=(20, 14, 20, 10))
        header.grid(row=0, column=0, sticky="ew")
        self.city_title = ttk.Label(header, text=self.current_city,
                                    style="Title.TLabel")
        self.city_title.pack(side="left")
        self.meta_lbl = ttk.Label(header, text="", style="Dim.TLabel",
                                  font=("Microsoft YaHei UI", 10))
        self.meta_lbl.pack(side="left", padx=(16, 0), pady=(6, 0))

        # Notebook + 面板
        self.nb = ttk.Notebook(content)
        self.nb.grid(row=1, column=0, sticky="nsew", padx=(16, 16), pady=(0, 10))
        self.nb.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        self._build_tabs()

    def _build_tabs(self) -> None:
        # 首屏：广东省地图（悬停高亮 / 点击选择）
        self.map_panel = MapPanel(self.nb)
        self.map_panel.set_select_callback(self._on_map_select)
        self.map_panel.set_selected(self.current_city)
        self.nb.add(self.map_panel.frame, text="广东省地图")
        # 6 个维度面板
        for dt in DataType:
            panel_cls = PANEL_CLASSES[dt]
            panel = panel_cls(self.nb)
            # 绑定「刷新本模块」按钮回调
            panel.set_refresh_callback(lambda d=dt: self._load_dimension(d, force=True))
            self.nb.add(panel.frame, text=dt.label)
            self.panels[dt] = panel
        # 跨城对比面板
        self.compare_panel = ComparePanel(self.nb)
        self.compare_panel.set_refresh_callback(self._on_refresh_compare)
        self.nb.add(self.compare_panel.frame, text="跨城对比")

    # ================================================================== 数据加载
    def load_city(self, city: str) -> None:
        """切换城市：重置各维度面板为加载占位，不预抓数据。
        各维度在首次切到对应 Tab 时按需抓取（见 _on_tab_changed）。
        """
        self.current_city = city
        self.city_title.configure(text=city)
        self._update_city_info()
        # 同步侧栏 Listbox 选中
        for i in range(self.city_list.size()):
            if self.city_list.get(i).strip() == city:
                self.city_list.selection_clear(0, "end")
                self.city_list.selection_set(i)
                self.city_list.activate(i)
                break
        # 同步地图已选状态
        if hasattr(self, "map_panel"):
            self.map_panel.set_selected(city)
        # 重置各维度面板为「加载中」占位，清空旧城市数据
        for panel in self.panels.values():
            panel.show_loading(city)
        self.meta_lbl.configure(text="")
        # 重置已加载维度集合（对比数据与当前城市无关，不重置 _compare_loaded）
        self._loaded_dims.clear()
        self.set_status(f"已切换到 {city}，请选择维度查看")
        # 切城市不会触发 <<NotebookTabChanged>> 事件，需主动加载当前 Tab 对应维度
        # 否则用户停在某个维度 Tab 时数据永远停留在「加载中」占位
        # 注意：跨城对比与当前城市无关，切城市时不重新抓取对比数据
        try:
            current = self.nb.select()
        except tk.TclError:
            return
        for dt, panel in self.panels.items():
            if current == str(panel.frame):
                self._load_dimension(dt)
                return

    def _load_dimension(self, dt: DataType, force: bool = False) -> None:
        """按需抓取当前城市的单个维度数据（后台线程）。

        force=True 时强制刷新（用于「刷新本模块」按钮），否则已加载则跳过。
        """
        if not force and dt in self._loaded_dims:
            return
        panel = self.panels.get(dt)
        if panel is None:
            return
        panel.show_loading(self.current_city)
        self.set_status(f"正在抓取 {self.current_city}「{dt.label}」数据…")
        city = self.current_city  # 快照：防止线程中城市被切换

        def worker() -> None:
            with self._fetch_lock:
                try:
                    snap = self.dm.get(city, dt)
                except Exception as e:  # noqa: BLE001
                    self.root.after(0, lambda: self.set_status(f"抓取失败：{e}"))
                    return
                self.root.after(0, lambda: self._apply_dimension(dt, snap))

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _apply_dimension(self, dt: DataType, snap: "CitySnapshot") -> None:
        """单个维度抓取完成回调：更新对应面板。"""
        self._loaded_dims.add(dt)
        panel = self.panels.get(dt)
        if panel is not None:
            panel.update(snap)
        self.meta_lbl.configure(text=f"更新于 {snap.timestamp}")
        self.set_status(f"{self.current_city}「{dt.label}」数据已加载")

    # ------------------------------------------------------------------ 地图
    def _on_map_select(self, city: str) -> None:
        """地图点击城市时的回调：切换城市并跳转到天气 Tab 触发加载。"""
        if city == self.current_city:
            return
        self.load_city(city)
        # 跳转到天气 Tab（地图后第一个维度），_on_tab_changed 会自动触发该维度抓取
        try:
            self.nb.select(1)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ 对比
    def _on_tab_changed(self, _evt) -> None:
        """切换 Tab 时按需加载：维度 Tab 首次进入抓取该维度，对比 Tab 首次进入抓取对比。"""
        try:
            current = self.nb.select()
        except tk.TclError:
            return
        # 维度面板按需加载
        for dt, panel in self.panels.items():
            if current == str(panel.frame) and dt not in self._loaded_dims:
                self._load_dimension(dt)
                return
        # 对比面板首次进入自动抓取
        if current == str(self.compare_panel.frame) and not self._compare_loaded:
            # 首次切到对比 Tab，自动抓取当前选中维度
            self._on_refresh_compare()

    def _on_refresh_compare(self) -> None:
        if self._compare_thread and self._compare_thread.is_alive():
            return
        label = self.compare_panel.dim_combo.get()
        dt = self._dim_labels.get(label, DataType.WEATHER)
        self.set_status(f"正在抓取 21 市「{dt.label}」数据…")
        self.compare_panel.btn.configure(state="disabled")
        # 立即显示加载占位，避免旧图表停留
        self.compare_panel.show_loading()

        def worker() -> None:
            try:
                snaps = self.dm.refresh_all_cities(dt)
            except Exception as e:  # noqa: BLE001
                self.root.after(0, lambda: self.set_status(f"对比抓取失败：{e}"))
                self.root.after(0, lambda: self.compare_panel.btn.configure(state="normal"))
                return
            self.root.after(0, lambda: self._apply_compare(dt, snaps))

        self._compare_thread = threading.Thread(target=worker, daemon=True)
        self._compare_thread.start()

    def _apply_compare(self, dt: DataType, snaps: dict) -> None:
        self._compare_loaded = True
        self.compare_panel.update_compare(dt, snaps)
        self.compare_panel.btn.configure(state="normal")
        self.set_status(f"对比完成：{dt.label} · {len(snaps)} 市")

    # ------------------------------------------------------------------ 操作
    def _on_refresh_current(self) -> None:
        """刷新当前城市全部 6 个维度数据（不含跨城对比）。"""
        self._loaded_dims.clear()
        for panel in self.panels.values():
            panel.show_loading(self.current_city)
        target_city = self.current_city  # 快照城市名，避免刷新过程中切城市导致数据错位
        self.set_status(f"正在刷新 {target_city} 全部维度数据…")
        # 串行抓取各维度（共享 _fetch_lock，避免并发触发反爬）
        def worker() -> None:
            with self._fetch_lock:
                for dt in DataType:
                    try:
                        snap = self.dm.get(target_city, dt)
                        # 若刷新过程中已切城市，跳过更新（避免旧城市数据覆盖新城市面板）
                        self.root.after(0, lambda d=dt, s=snap, c=target_city:
                                        self._apply_dimension_safe(d, s, c))
                    except Exception as e:  # noqa: BLE001
                        self.root.after(0, lambda msg=f"{dt.label} 抓取失败：{e}":
                                        self.set_status(msg))
                        continue
                self.root.after(0, lambda: self.set_status(
                    f"{target_city} 全部维度数据已刷新"))
        threading.Thread(target=worker, daemon=True).start()

    def _apply_dimension_safe(self, dt: DataType, snap: "CitySnapshot", city: str) -> None:
        """带城市校验的维度更新：若用户已切换城市则丢弃旧城市数据。"""
        if self.current_city != city:
            return
        self._apply_dimension(dt, snap)

    def set_status(self, text: str) -> None:
        self.status.configure(text=text)

    def _on_open_robot(self) -> None:
        """打开 AI 助手窗口。"""
        RobotWindow(self.root, data_manager=self.dm)

    def run(self) -> None:
        self.root.mainloop()
