"""AI 助手配置对话框：模型选择 + API Key 输入 + 测试连接。"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.llm_client import PRESET_MODELS, CUSTOM_MODEL, LLMModel, LLMClient
from .theme import COLORS


class RobotConfigDialog(tk.Toplevel):
    """模型配置弹窗。"""

    def __init__(self, parent: tk.Widget, client: LLMClient,
                 on_activated=None) -> None:
        super().__init__(parent)
        self._client = client
        self._on_activated = on_activated  # 激活成功回调
        self._selected_model: LLMModel = PRESET_MODELS[0]
        self._destroyed = False

        self.title("AI 助手配置")
        self.resizable(False, False)
        self.configure(bg=COLORS["bg"])
        self.transient(parent)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._build()
        self._on_model_select()  # 初始显示

        # 居中显示
        self.update_idletasks()
        w, h = 460, 400
        px = parent.winfo_rootx() + (parent.winfo_width() - w) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - h) // 2
        self.geometry(f"{w}x{h}+{px}+{py}")

    def _build(self) -> None:
        pad = {"padx": 20, "pady": (0, 4)}

        # 标题
        ttk.Label(self, text="AI 助手配置",
                  style="Title.TLabel", background=COLORS["bg"]).pack(
            anchor="w", padx=20, pady=(20, 16))

        # ---- 模型选择 ----
        ttk.Label(self, text="选择模型", style="Dim.TLabel",
                  background=COLORS["bg"]).pack(anchor="w", **pad)
        model_names = [m.name for m in PRESET_MODELS] + [CUSTOM_MODEL.name]
        self._model_var = tk.StringVar(value=model_names[0])
        self._model_combo = ttk.Combobox(self, textvariable=self._model_var,
                                         values=model_names, state="readonly")
        self._model_combo.pack(fill="x", padx=20, pady=(0, 6))
        self._model_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_model_select())

        # 模型详情
        self._model_info = ttk.Label(self, text="", style="Dim.TLabel",
                                     background=COLORS["bg"],
                                     font=("Microsoft YaHei UI", 9))
        self._model_info.pack(anchor="w", padx=20, pady=(0, 10))

        # 自定义模型输入区（默认隐藏，由 _on_model_select 控制显示）
        self._custom_frame = ttk.Frame(self)
        self._custom_frame.configure(style="Card.TFrame")

        ttk.Label(self._custom_frame, text="自定义 Base URL",
                  style="Dim.TLabel").pack(anchor="w", padx=10, pady=(8, 0))
        self._custom_url = ttk.Entry(self._custom_frame)
        self._custom_url.pack(fill="x", padx=10, pady=(2, 6))
        self._custom_url.insert(0, "https://")

        ttk.Label(self._custom_frame, text="自定义 Model 名称",
                  style="Dim.TLabel").pack(anchor="w", padx=10, pady=(0, 0))
        self._custom_model = ttk.Entry(self._custom_frame)
        self._custom_model.pack(fill="x", padx=10, pady=(2, 8))

        # ---- API Key ----
        self._key_label = ttk.Label(self, text="API Key", style="Dim.TLabel",
                                    background=COLORS["bg"])
        self._key_label.pack(anchor="w", **pad)
        self._key_var = tk.StringVar()
        self._key_entry = ttk.Entry(self, textvariable=self._key_var,
                                    show="●")
        self._key_entry.pack(fill="x", padx=20, pady=(0, 4))
        # 确保屏蔽密码框支持复制粘贴
        self._key_entry.bind("<Control-c>", lambda e: (
            self.clipboard_clear(),
            self.clipboard_append(self._key_var.get()),
            "break"))
        self._key_entry.bind("<Control-v>", lambda e: (
            self._key_entry.insert("insert", self.clipboard_get()),
            "break"))
        self._key_entry.bind("<Control-a>", lambda e: (
            self._key_entry.selection_range(0, "end"),
            "break"))
        self._key_entry.bind("<Button-3>", self._on_key_rclick)

        # 提示
        ttk.Label(self, text="API Key 仅内存保存，关闭程序后自动清除",
                  style="Dim.TLabel", background=COLORS["bg"],
                  font=("Microsoft YaHei UI", 8)).pack(
            anchor="w", padx=20, pady=(0, 12))

        # ---- 按钮区 ----
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x", padx=20, pady=(0, 16))

        self._test_btn = ttk.Button(btn_frame, text="测试连接",
                                    command=self._on_test)
        self._test_btn.pack(side="left")

        self._status_lbl = ttk.Label(btn_frame, text="", style="Dim.TLabel",
                                     background=COLORS["bg"])
        self._status_lbl.pack(side="left", padx=12)

        ttk.Button(btn_frame, text="激活助手", style="Accent.TButton",
                   command=self._on_activate).pack(side="right")

    # ------------------------------------------------------------------ 事件
    def _on_key_rclick(self, event) -> None:
        """API Key 输入框右键菜单：复制 / 粘贴。"""
        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="复制", command=lambda: (
            self.clipboard_clear(),
            self.clipboard_append(self._key_var.get()),
        ))
        menu.add_command(label="粘贴", command=lambda: (
            self._key_entry.insert("insert", self.clipboard_get()),
        ))
        menu.post(event.x_root, event.y_root)

    def _on_model_select(self) -> None:
        name = self._model_var.get()
        if name == CUSTOM_MODEL.name:
            self._selected_model = CUSTOM_MODEL
            self._model_info.configure(text="手动输入 OpenAI 兼容的 API 地址和模型名")
            self._custom_frame.pack(fill="x", padx=20, pady=(0, 10),
                                    before=self._key_label)
            self.update_idletasks()
            self.geometry("460x500")
        else:
            for m in PRESET_MODELS:
                if m.name == name:
                    self._selected_model = m
                    break
            self._model_info.configure(
                text=f"厂商：{self._selected_model.provider}  "
                f"模型：{self._selected_model.model}")
            self._custom_frame.pack_forget()
            self.update_idletasks()
            self.geometry("460x400")

    def _get_config(self) -> tuple[str, str, str]:
        """获取当前 UI 中的配置。返回 (api_key, model, base_url)。"""
        api_key = self._key_var.get().strip()

        if self._selected_model is CUSTOM_MODEL:
            model = self._custom_model.get().strip()
            base_url = self._custom_url.get().strip()
        else:
            model = self._selected_model.model
            base_url = self._selected_model.base_url

        return api_key, model, base_url

    def _on_test(self) -> None:
        api_key, model, base_url = self._get_config()
        if not api_key:
            self._status_lbl.configure(text="请输入 API Key", foreground=COLORS["warning"])
            return
        if not model:
            self._status_lbl.configure(text="请输入模型名称", foreground=COLORS["warning"])
            return
        if not base_url or not base_url.startswith("http"):
            self._status_lbl.configure(text="请输入有效的 Base URL", foreground=COLORS["warning"])
            return

        self._test_btn.configure(state="disabled")
        self._status_lbl.configure(text="正在测试连接…", foreground=COLORS["fg_dim"])

        self._client.configure(api_key, model, base_url)

        import threading

        def worker() -> None:
            ok, msg = self._client.test_connection()
            self.after(0, lambda: self._on_test_result(ok, msg))

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _on_test_result(self, ok: bool, msg: str) -> None:
        if self._destroyed:
            return
        self._test_btn.configure(state="normal")
        color = COLORS["accent_2"] if ok else COLORS["danger"]
        self._status_lbl.configure(text=msg, foreground=color)

    def _on_activate(self) -> None:
        api_key, model, base_url = self._get_config()
        if not api_key:
            self._status_lbl.configure(text="请输入 API Key", foreground=COLORS["warning"])
            return
        if not model:
            self._status_lbl.configure(text="请输入模型名称", foreground=COLORS["warning"])
            return
        if not base_url or not base_url.startswith("http"):
            self._status_lbl.configure(text="请输入有效的 Base URL", foreground=COLORS["warning"])
            return

        self._client.configure(api_key, model, base_url)

        self._status_lbl.configure(text="正在激活…", foreground=COLORS["fg_dim"])

        import threading

        def worker() -> None:
            ok, msg = self._client.test_connection()
            if ok:
                self.after(0, self._on_activated_success)
            else:
                self.after(0, lambda: self._on_test_result(ok, msg))

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _on_activated_success(self) -> None:
        if self._destroyed:
            return
        api_key, model, base_url = self._get_config()
        # 显示名：预设模型用预设名，自定义用 model id
        display_name = self._selected_model.name
        if self._selected_model is CUSTOM_MODEL:
            display_name = f"自定义·{model}"
        if self._on_activated:
            self._on_activated(display_name, model)
        self.destroy()

    def _on_close(self) -> None:
        self._destroyed = True
        self.destroy()