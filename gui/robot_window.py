"""AI 助手聊天窗口：独立 Toplevel，支持多模型对话。

AI 通过 function calling 自主决定查询哪些城市哪些维度的数据，
也可以回答与应用无关的问题。

布局：
┌──────────────────────────────────────────────┐
│  [机器人状态图]  AI 助手 · 模型名   [配置]    │
├──────────────────────────────────────────────┤
│  聊天消息区（Canvas + 滚动）                    │
├──────────────────────────────────────────────┤
│  [输入框]                        [停止] [发送] │
│  [清空对话]                                  │
└──────────────────────────────────────────────┘
"""

from __future__ import annotations

import json
import os
import time
import tkinter as tk
from tkinter import ttk
import threading

from core.llm_client import LLMClient
from core.models import DataType
from .robot_config_dialog import RobotConfigDialog
from .theme import COLORS


# 机器人图片路径
ROBOT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "robot")
ROBOT_IMAGES = {
    "idle": os.path.join(ROBOT_DIR, "初态.png"),
    "thinking": os.path.join(ROBOT_DIR, "思考中.png"),
    "greeting": os.path.join(ROBOT_DIR, "招手.png"),
}

# 系统提示词
SYSTEM_PROMPT = (
    "你是 IntelliCity 的 AI 助手，专注于广东省城市态势智能分析。"
    "你可以通过工具查询广东省 21 个地级市的 6 个维度数据："
    "天气与AQI、经济产业、能源消耗、新闻热点、房价趋势、人口变化。\n"
    "使用规则：\n"
    "1. 当用户询问城市相关数据时，主动调用 query_city_data 工具查询；"
    "如果不确定支持哪些城市，先调用 list_cities。\n"
    "2. 可以同时查询多个城市或多个维度进行对比分析。\n"
    "3. 当用户问与应用无关的问题时，正常回答即可。\n"
    "4. 请用简洁、专业的中文回答。"
)

# 工具定义（OpenAI function calling 格式）
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_cities",
            "description": "列出本应用支持的所有广东省城市",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_city_data",
            "description": (
                "查询广东省某城市的态势数据。支持 6 个维度："
                "weather(天气与AQI)、economy(经济产业)、energy(能源消耗)、"
                "news(新闻热点)、housing(房价趋势)、population(人口变化)。"
                "也可传 'all' 获取全部维度。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "广东省城市中文名，如：广州、深圳、珠海等",
                    },
                    "dimension": {
                        "type": "string",
                        "enum": ["weather", "economy", "energy", "news", "housing", "population", "all"],
                        "description": "要查询的数据维度",
                    },
                },
                "required": ["city", "dimension"],
            },
        },
    },
]

# 维度名映射
DIM_MAP = {
    "weather": DataType.WEATHER,
    "economy": DataType.ECONOMY,
    "energy": DataType.ENERGY,
    "news": DataType.NEWS,
    "housing": DataType.HOUSING,
    "population": DataType.POPULATION,
}


def _format_payload(dt: DataType, p: dict) -> str:
    """格式化单个维度的 payload 为简洁文本。"""
    if dt == DataType.WEATHER:
        cur = p.get("current", {})
        aqi = p.get("aqi", {})
        fc = p.get("forecast", [])
        parts = []
        if cur:
            parts.append(
                f"当前：{cur.get('temp', '?')}°C，{cur.get('condition', '?')}，"
                f"湿度{cur.get('humidity', '?')}%，"
                f"{cur.get('wind_direction', '?')}风{cur.get('wind_force', '?')}级"
            )
        if aqi:
            parts.append(f"AQI：{aqi.get('value', '?')}，{aqi.get('level', '?')}")
        if fc:
            fc_str = "，".join(
                f"{d.get('date', '?')} {d.get('condition', '?')} "
                f"{d.get('low', '?')}~{d.get('high', '?')}°C"
                for d in fc[:7]
            )
            parts.append(f"7天预报：{fc_str}")
        return "\n".join(parts)

    if dt == DataType.ECONOMY:
        return (
            f"2025年GDP：{p.get('gdp_yi', '?')}亿元，"
            f"增速{p.get('gdp_growth_rate', '?')}%，"
            f"人均GDP：{p.get('gdp_per_capita', '?')}元；"
            f"产业结构：第一产业{p.get('structure', {}).get('primary', '?')}%，"
            f"第二产业{p.get('structure', {}).get('secondary', '?')}%，"
            f"第三产业{p.get('structure', {}).get('tertiary', '?')}%"
        )

    if dt == DataType.ENERGY:
        prices = p.get("prices", {})
        water = prices.get("water", {}) if prices else {}
        elec = prices.get("electricity", {}) if prices else {}
        parts = [
            f"年用电量：{p.get('total_kwh_wan', '?')}万千瓦时；"
            f"居民电价：{elec.get('residential', '?')}元/kWh，"
            f"工业电价：{elec.get('industrial', '?')}元/kWh，"
            f"商业电价：{elec.get('commercial', '?')}元/kWh；"
            f"居民水价：{water.get('residential', '?')}元/m³，"
            f"工业水价：{water.get('industrial', '?')}元/m³，"
            f"商业水价：{water.get('commercial', '?')}元/m³",
        ]
        struct = p.get("structure", {})
        if struct:
            struct_str = "，".join(f"{k}：{v}%" for k, v in struct.items())
            parts.append(f"用电结构：{struct_str}")
        return "\n".join(parts)

    if dt == DataType.NEWS:
        hotspots = p.get("hotspots", [])
        if not hotspots:
            return "暂无热点新闻"
        items = []
        for h in hotspots[:5]:
            summary = h.get("summary", "")
            if len(summary) > 100:
                summary = summary[:100] + "…"
            items.append(f"- {h.get('title', '?')}（{h.get('source', '')} {h.get('time', '')}）\n  {summary}")
        return "\n".join(items)

    if dt == DataType.HOUSING:
        return (
            f"均价：{p.get('avg_price', '?')}元/m²，"
            f"环比{p.get('mom_change', '?')}%，"
            f"同比{p.get('yoy_change', '?')}%"
        )

    if dt == DataType.POPULATION:
        age = p.get("age_structure", {})
        trend = p.get("trend", [])
        parts = [
            f"常住人口：{p.get('total_wan', '?')}万人，"
            f"自然增长率：{p.get('natural_growth_rate', '?')}‰，"
            f"机械增长率：{p.get('mechanical_growth_rate', '?')}‰",
        ]
        if age:
            age_str = "，".join(f"{k}：{v}%" for k, v in age.items())
            parts.append(f"年龄结构：{age_str}")
        if trend:
            trend_str = " → ".join(
                f"{t.get('year', '?')}年{t.get('pop', '?')}万" for t in trend
            )
            parts.append(f"人口趋势：{trend_str}")
        return "\n".join(parts)

    return ""


class RobotWindow(tk.Toplevel):
    """AI 助手独立窗口。"""

    def __init__(self, parent: tk.Widget, data_manager=None) -> None:
        super().__init__(parent)
        self._client = LLMClient()
        self._activated = False
        self._model_name = ""
        self._messages: list[dict[str, str]] = []  # 对话历史（不含系统提示词）
        self._chat_thread: threading.Thread | None = None
        self._stop_requested = False
        self._gen = 0  # 递增计数器，用于区分新旧线程的回调
        self._robot_photos: dict[str, tk.PhotoImage] = {}
        self._ai_label: tk.Label | None = None  # 当前 AI 回复气泡的 Label
        self._last_ui_update = 0.0  # 流式输出节流用
        self._robot_state = "idle"  # 当前机器人状态
        self._robot_anim_id: str | None = None  # after 动画 ID
        self._data_manager = data_manager

        self.title("AI 助手")
        self.minsize(400, 500)
        self.configure(bg=COLORS["bg"])
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._load_images()
        self._build()

        # 居中显示
        self.update_idletasks()
        w, h = 520, 680
        px = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{px}+{py}")

        # 初始状态：未激活
        self._set_robot_state("idle")
        self._add_system_message("AI 助手未激活，请点击右上角「配置」按钮设置 API Key 和模型。")

    # ------------------------------------------------------------------ 图片
    def _load_images(self) -> None:
        """加载机器人状态图片并缩放。"""
        try:
            from PIL import Image, ImageTk
            for key, path in ROBOT_IMAGES.items():
                if os.path.exists(path):
                    img = Image.open(path)
                    img = img.resize((100, 100), Image.LANCZOS)
                    self._robot_photos[key] = ImageTk.PhotoImage(img)
        except ImportError:
            pass  # PIL 不可用时降级为文字

    # ------------------------------------------------------------------ 布局
    def _build(self) -> None:
        # ---- 顶栏 ----
        top = ttk.Frame(self, style="Card.TFrame")
        top.pack(fill="x", padx=0, pady=0)
        top.configure(padding=(12, 8))

        # 机器人图片
        self._robot_lbl = ttk.Label(top)
        if "idle" in self._robot_photos:
            self._robot_lbl.configure(image=self._robot_photos["idle"])
        else:
            self._robot_lbl.configure(text="🤖", font=("Microsoft YaHei UI", 28))
        self._robot_lbl.pack(side="left", padx=(0, 10))

        # 标题
        text_frame = ttk.Frame(top)
        text_frame.pack(side="left")
        ttk.Label(text_frame, text="AI 助手",
                  font=("Microsoft YaHei UI", 14, "bold"),
                  foreground=COLORS["fg"]).pack(anchor="w")
        self._status_lbl = ttk.Label(text_frame, text="未激活",
                                     style="Dim.TLabel",
                                     font=("Microsoft YaHei UI", 9))
        self._status_lbl.pack(anchor="w")

        # 配置按钮
        self._config_btn = ttk.Button(top, text="配置", style="Accent.TButton",
                                      command=self._open_config)
        self._config_btn.pack(side="right")

        # ---- 分隔线 ----
        ttk.Separator(self, orient="horizontal").pack(fill="x")

        # ---- 聊天消息区 ----
        chat_frame = ttk.Frame(self)
        chat_frame.pack(fill="both", expand=True, padx=0, pady=0)
        chat_frame.rowconfigure(0, weight=1)
        chat_frame.columnconfigure(0, weight=1)

        self._chat_canvas = tk.Canvas(chat_frame, bg=COLORS["bg"],
                                      highlightthickness=0)
        self._chat_scroll = ttk.Scrollbar(chat_frame, orient="vertical",
                                          command=self._chat_canvas.yview)
        self._chat_inner = ttk.Frame(self._chat_canvas)

        self._chat_inner.bind("<Configure>",
                              lambda _e: self._chat_canvas.configure(
                                  scrollregion=self._chat_canvas.bbox("all")))
        self._chat_canvas.create_window((0, 0), window=self._chat_inner,
                                        anchor="nw", tags="inner")
        self._chat_canvas.configure(yscrollcommand=self._chat_scroll.set)

        self._chat_canvas.grid(row=0, column=0, sticky="nsew")
        self._chat_scroll.grid(row=0, column=1, sticky="ns")

        # 鼠标滚轮
        self._chat_canvas.bind("<Enter>",
                               lambda _e: self._chat_canvas.bind_all(
                                   "<MouseWheel>", self._on_mousewheel))
        self._chat_canvas.bind("<Leave>",
                               lambda _e: self._chat_canvas.unbind_all(
                                   "<MouseWheel>"))
        # Canvas 宽度跟随
        self._chat_canvas.bind("<Configure>",
                               lambda _e: self._chat_canvas.itemconfig(
                                   "inner", width=self._chat_canvas.winfo_width()))

        # ---- 输入区 ----
        input_frame = ttk.Frame(self, style="Card.TFrame")
        input_frame.pack(fill="x", padx=0, pady=0)
        input_frame.configure(padding=(12, 8))

        self._input_text = tk.Text(input_frame, height=3, wrap="word",
                                   bg=COLORS["bg_alt"], fg=COLORS["fg"],
                                   font=("Microsoft YaHei UI", 10),
                                   relief="flat", borderwidth=0,
                                   padx=8, pady=6,
                                   insertbackground=COLORS["fg"])
        self._input_text.pack(fill="x", pady=(0, 6))
        self._input_text.bind("<Return>", self._on_enter)
        self._input_text.bind("<Shift-Return>", lambda _e: None)  # Shift+Enter 换行
        self._input_text.configure(state="disabled")

        btn_frame = ttk.Frame(input_frame)
        btn_frame.pack(fill="x")

        self._clear_btn = ttk.Button(btn_frame, text="清空对话",
                                     command=self._on_clear_confirm)
        self._clear_btn.pack(side="left")

        # 停止生成按钮（默认隐藏）
        self._stop_btn = ttk.Button(btn_frame, text="停止生成",
                                    command=self._on_stop)

        self._send_btn = ttk.Button(btn_frame, text="发送", style="Accent.TButton",
                                    command=self._on_send)
        self._send_btn.pack(side="right")
        self._send_btn.configure(state="disabled")

    # ------------------------------------------------------------------ 机器人状态
    def _set_robot_state(self, state: str) -> None:
        """切换机器人图片并管理闲时动画循环。"""
        self._robot_state = state

        # 显示图片
        if state in self._robot_photos:
            self._robot_lbl.configure(image=self._robot_photos[state])
        else:
            icons = {"idle": "🤖", "thinking": "💭", "greeting": "👋"}
            self._robot_lbl.configure(text=icons.get(state, "🤖"),
                                      font=("Microsoft YaHei UI", 28))

        # 思考中时停止动画；其他状态仅在已激活时启动 idle↔greeting 循环
        self._cancel_anim()
        if state != "thinking" and self._activated:
            self._schedule_anim()

    def _cancel_anim(self) -> None:
        """取消动画定时器。"""
        if self._robot_anim_id is not None:
            self.after_cancel(self._robot_anim_id)
            self._robot_anim_id = None

    def _schedule_anim(self) -> None:
        """调度 1 秒后的 idle↔greeting 切换。"""
        next_state = "greeting" if self._robot_state == "idle" else "idle"
        self._robot_anim_id = self.after(1000, lambda: self._set_robot_state(next_state))

    # ------------------------------------------------------------------ 消息渲染
    def _add_system_message(self, text: str) -> None:
        """添加系统提示消息（居中，灰色）。"""
        row = ttk.Frame(self._chat_inner)
        row.pack(fill="x", padx=40, pady=(10, 2))
        lbl = ttk.Label(row, text=text, style="Dim.TLabel",
                        font=("Microsoft YaHei UI", 9),
                        wraplength=400, justify="center",
                        anchor="center")
        lbl.pack(expand=True)
        self._scroll_to_bottom()

    def _add_user_message(self, text: str) -> None:
        """添加用户消息（右对齐，蓝色气泡）。"""
        row = ttk.Frame(self._chat_inner)
        row.pack(fill="x", padx=16, pady=(8, 2))

        # 右侧占位撑开
        ttk.Frame(row).pack(side="left", fill="x", expand=True)

        bubble = tk.Frame(row, bg=COLORS["accent"], padx=12, pady=8)
        bubble.pack(side="right")

        lbl = tk.Label(bubble, text=text, bg=COLORS["accent"],
                       fg="#ffffff", font=("Microsoft YaHei UI", 10),
                       wraplength=300, justify="left")
        lbl.pack()
        self._make_copyable(lbl)

        self._scroll_to_bottom()

    def _add_ai_message_frame(self) -> tk.Label:
        """创建 AI 消息气泡框架，返回内部 Label 用于流式追加。"""
        row = ttk.Frame(self._chat_inner)
        row.pack(fill="x", padx=16, pady=(8, 2))

        bubble = tk.Frame(row, bg="#f1f5f9", padx=12, pady=8)
        bubble.pack(side="left")

        lbl = tk.Label(bubble, text="", bg="#f1f5f9",
                       fg=COLORS["fg"], font=("Microsoft YaHei UI", 10),
                       wraplength=300, justify="left", anchor="w")
        lbl.pack()
        self._make_copyable(lbl)

        self._scroll_to_bottom()
        return lbl

    def _make_copyable(self, lbl: tk.Label) -> None:
        """为 Label 气泡添加右键复制和 Ctrl+C 支持。"""
        def copy() -> None:
            text = lbl.cget("text")
            if text:
                self.clipboard_clear()
                self.clipboard_append(text)

        lbl.bind("<Button-3>", lambda e: _show_copy_menu(e, copy))

        def _show_copy_menu(event, do_copy):
            menu = tk.Menu(self, tearoff=0)
            menu.add_command(label="复制", command=do_copy)
            menu.post(event.x_root, event.y_root)

    def _scroll_to_bottom(self) -> None:
        """滚动到底部。"""
        self._chat_canvas.update_idletasks()
        self._chat_canvas.yview_moveto(1.0)

    def _on_mousewheel(self, event) -> None:
        self._chat_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ------------------------------------------------------------------ 配置
    def _open_config(self) -> None:
        """打开配置对话框。"""
        RobotConfigDialog(self, self._client, on_activated=self._on_activated)

    def _on_activated(self, model_name: str, model_id: str) -> None:
        """配置激活成功回调。"""
        self._activated = True
        self._model_name = model_name
        tool_note = ""
        if not self._client.supports_tools:
            tool_note = "（该模型不支持工具调用，无法查询城市数据）"
        self._status_lbl.configure(text=f"已激活 · {model_name}{tool_note}",
                                   foreground=COLORS["accent_2"])
        self._config_btn.configure(text="更换配置")
        self._input_text.configure(state="normal")
        self._send_btn.configure(state="normal")
        self._set_robot_state("greeting")
        self._add_system_message(
            f"AI 助手已激活，模型：{model_name}{tool_note}。"
            "你可以问我任何问题，涉及广东省城市数据时我会自动查询。"
        )
        self._input_text.focus_set()

    # ------------------------------------------------------------------ 发送
    def _on_enter(self, event) -> None:
        """Enter 发送，Shift+Enter 换行。"""
        if event.state & 0x1:  # Shift
            return
        self._on_send()
        return "break"

    def _on_send(self) -> None:
        if not self._activated:
            return
        if self._chat_thread and self._chat_thread.is_alive():
            return

        text = self._input_text.get("1.0", "end-1c").strip()
        if not text:
            return

        # 清空输入框
        self._input_text.delete("1.0", "end")

        # 禁用发送（防止 greeting 动画期间重复发送）
        self._send_btn.configure(state="disabled")
        self._input_text.configure(state="disabled")

        # 添加用户消息
        self._add_user_message(text)
        self._messages.append({"role": "user", "content": text})

        # 创建 AI 气泡
        self._set_robot_state("greeting")
        self.after(600, self._start_thinking)

    def _start_thinking(self) -> None:
        """开始 AI 思考并发送请求。"""
        self._set_robot_state("thinking")
        self._stop_requested = False
        self._gen += 1
        current_gen = self._gen

        # 显示停止按钮，隐藏发送按钮
        self._send_btn.pack_forget()
        self._stop_btn.pack(side="right")

        self._ai_label = self._add_ai_message_frame()
        self._last_ui_update = 0.0
        full_response: list[str] = []

        def worker() -> None:
            try:
                # 构造消息：系统提示词 + 对话历史
                msgs = [{"role": "system", "content": SYSTEM_PROMPT}] + self._messages

                for chunk in self._client.chat_with_tools(
                    msgs, TOOLS,
                    tool_dispatcher=self._dispatch_tool,
                    on_tool_call=lambda n, a: self._on_tool_call_ui(n, a, current_gen),
                ):
                    if self._stop_requested:
                        full_response.append("\n\n[已停止生成]")
                        break
                    full_response.append(chunk)
                    # 节流：最多每 80ms 刷新一次 UI
                    now = time.time()
                    if now - self._last_ui_update >= 0.08:
                        self._last_ui_update = now
                        current = "".join(full_response)
                        self.after(0, lambda t=current, g=current_gen: self._update_ai_bubble(t, g))
            except Exception as e:
                full_response.append(f"\n\n[错误] {e}")
            finally:
                # 最后一次刷新确保完整显示
                current = "".join(full_response)
                self.after(0, lambda t=current, g=current_gen: self._on_response_done(t, g))

        self._chat_thread = threading.Thread(target=worker, daemon=True)
        self._chat_thread.start()

    # ------------------------------------------------------------------ 工具调度
    def _dispatch_tool(self, name: str, args_json: str) -> str:
        """执行工具调用，返回结果字符串。在后台线程中执行。"""
        try:
            args = json.loads(args_json) if args_json else {}
        except json.JSONDecodeError:
            return "参数解析失败"

        if name == "list_cities":
            from core.cities import GUANGDONG_CITIES
            return "支持的城市：" + "、".join(c.name for c in GUANGDONG_CITIES)

        if name == "query_city_data":
            city = args.get("city", "")
            dimension = args.get("dimension", "all")
            return self._query_city_data(city, dimension)

        return f"未知工具：{name}"

    def _query_city_data(self, city: str, dimension: str) -> str:
        """查询单个城市单维度数据。"""
        from core.cities import get_city_by_name

        if not self._data_manager:
            return "数据管理器不可用"

        if get_city_by_name(city) is None:
            return f"不支持的城市：{city}，本应用仅支持广东省 21 个地级市"

        if dimension == "all":
            parts = []
            for dim_key, dt in DIM_MAP.items():
                try:
                    snap = self._data_manager.get(city, dt)
                    parts.append(f"【{dt.label}】来源：{snap.source}\n{_format_payload(dt, snap.payload)}")
                except Exception as e:
                    parts.append(f"【{dt.label}】查询失败：{e}")
            return "\n\n".join(parts)

        if dimension in DIM_MAP:
            dt = DIM_MAP[dimension]
            try:
                snap = self._data_manager.get(city, dt)
                return f"【{dt.label}】来源：{snap.source}\n{_format_payload(dt, snap.payload)}"
            except Exception as e:
                return f"查询失败：{e}"

        return f"未知维度：{dimension}"

    def _on_tool_call_ui(self, name: str, args_json: str, gen: int = 0) -> None:
        """工具调用时的 UI 提示（在后台线程触发，通过 after 切回主线程）。"""
        if gen != 0 and gen != self._gen:
            return
        try:
            args = json.loads(args_json) if args_json else {}
        except json.JSONDecodeError:
            args = {}

        if name == "query_city_data":
            tip = f"正在查询 {args.get('city', '?')} 的 {args.get('dimension', '?')} 数据…"
        elif name == "list_cities":
            tip = "正在查询支持的城市列表…"
        else:
            tip = f"正在执行 {name}…"

        self.after(0, lambda t=tip: self._update_ai_bubble(t, gen))

    # ------------------------------------------------------------------ 响应处理
    def _update_ai_bubble(self, text: str, gen: int = 0) -> None:
        """流式更新 AI 气泡内容。"""
        if gen != 0 and gen != self._gen:
            return
        if self._ai_label is not None and self._ai_label.winfo_exists():
            self._ai_label.configure(text=text)

    def _on_stop(self) -> None:
        """停止当前 AI 生成。"""
        self._stop_requested = True

    def _on_response_done(self, full_text: str, gen: int = 0) -> None:
        """AI 回复完成。"""
        if gen != 0 and gen != self._gen:
            return
        # 确保最终文本完整显示
        if self._ai_label is not None and self._ai_label.winfo_exists():
            self._ai_label.configure(text=full_text)

        self._set_robot_state("idle")

        # 仅当未被停止时才恢复 UI（防止旧线程干扰新对话）
        if not self._stop_requested:
            self._stop_btn.pack_forget()
            self._send_btn.pack(side="right")
            self._send_btn.configure(state="normal")
            self._input_text.configure(state="normal")
            self._input_text.focus_set()

        if full_text and not full_text.startswith("[错误]") and not self._stop_requested:
            self._messages.append({"role": "assistant", "content": full_text})

        self._ai_label = None
        self._chat_thread = None

    # ------------------------------------------------------------------ 清空
    def _on_clear_confirm(self) -> None:
        """确认是否清空对话。"""
        import tkinter.messagebox as mb
        if mb.askyesno("清空对话", "确定要清空当前对话吗？\n（对话历史和上下文将被清除）",
                       parent=self):
            self._on_clear()

    def _on_clear(self) -> None:
        """清空对话历史与上下文。"""
        self._stop_requested = True   # 中断正在运行的线程
        self._chat_thread = None      # 允许发送新消息
        self._ai_label = None
        self._messages = []           # 彻底清空上下文
        # 清空聊天区
        for w in self._chat_inner.winfo_children():
            w.destroy()
        if self._activated:
            tool_note = ""
            if not self._client.supports_tools:
                tool_note = "（该模型不支持工具调用）"
            self._add_system_message(f"对话已清空，模型：{self._model_name}{tool_note}")
        else:
            self._add_system_message("AI 助手未激活，请点击右上角「配置」按钮设置 API Key 和模型。")

    # ------------------------------------------------------------------ 关闭
    def _on_close(self) -> None:
        """关闭窗口：清空 API Key 和对话历史。"""
        self._stop_requested = True
        self._cancel_anim()
        self._client.reset()
        self._messages.clear()
        self.destroy()
