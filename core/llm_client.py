"""LLM 客户端：支持多模型、流式输出。

基于 openai SDK，兼容 OpenAI / DeepSeek / 所有 OpenAI 兼容 API。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Generator


# ---- 预设模型 -----------------------------------------------------------------
@dataclass
class LLMModel:
    """模型定义。"""
    name: str           # 显示名称
    provider: str       # 厂商
    model: str          # API model 参数
    base_url: str       # API 端点


PRESET_MODELS: list[LLMModel] = [
    LLMModel("DeepSeek-V3", "DeepSeek", "deepseek-chat",
             "https://api.deepseek.com"),
    LLMModel("DeepSeek-R1", "DeepSeek", "deepseek-reasoner",
             "https://api.deepseek.com"),
    LLMModel("通义千问-Plus", "阿里云", "qwen-plus",
             "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    LLMModel("通义千问-Max", "阿里云", "qwen-max",
             "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    LLMModel("智谱 GLM-4", "智谱AI", "glm-4",
             "https://open.bigmodel.cn/api/paas/v4"),
    LLMModel("智谱 GLM-4-Flash", "智谱AI", "glm-4-flash",
             "https://open.bigmodel.cn/api/paas/v4"),
    LLMModel("Kimi (Moonshot-8K)", "月之暗面", "moonshot-v1-8k",
             "https://api.moonshot.cn/v1"),
    LLMModel("Kimi (Moonshot-32K)", "月之暗面", "moonshot-v1-32k",
             "https://api.moonshot.cn/v1"),
]

# 自定义模型占位
CUSTOM_MODEL = LLMModel("自定义", "自定义", "", "")


# ---- 客户端 -------------------------------------------------------------------
@dataclass
class LLMConfig:
    """运行时配置（仅内存，不落盘）。"""
    api_key: str = ""
    model: str = ""
    base_url: str = ""


class LLMClient:
    """LLM 对话客户端。"""

    def __init__(self) -> None:
        self._config: LLMConfig = LLMConfig()
        self._client = None

    # ------------------------------------------------------------------ 配置
    def configure(self, api_key: str, model: str, base_url: str) -> None:
        """更新配置并重建客户端。"""
        self._config = LLMConfig(api_key=api_key, model=model, base_url=base_url)
        self._client = None  # 重建

    def reset(self) -> None:
        """清空配置（关闭程序时调用）。"""
        self._config = LLMConfig()
        self._client = None

    @property
    def is_configured(self) -> bool:
        return bool(self._config.api_key and self._config.model)

    @property
    def supports_tools(self) -> bool:
        """该模型是否支持 function calling / tools。

        deepseek-reasoner (R1) 不支持 tools，需降级为普通对话。
        """
        model = self._config.model.lower()
        if "reasoner" in model or "r1" in model:
            return False
        return True

    # ------------------------------------------------------------------ 客户端
    def _get_client(self):
        """懒初始化 OpenAI 客户端。"""
        if self._client is None:
            from openai import OpenAI
            self._client = OpenAI(
                api_key=self._config.api_key,
                base_url=self._config.base_url,
            )
        return self._client

    # ------------------------------------------------------------------ 测试连接
    def test_connection(self) -> tuple[bool, str]:
        """测试 API Key 是否有效。返回 (成功, 消息)。

        使用轻量 chat completion 测试（比 models.list() 兼容性更好）。
        """
        if not self.is_configured:
            return False, "请先配置 API Key 和模型"
        try:
            client = self._get_client()
            client.chat.completions.create(
                model=self._config.model,
                messages=[{"role": "user", "content": "hi"}],
                max_tokens=1,
                timeout=15,
            )
            return True, "连接成功"
        except Exception as e:
            msg = str(e)
            if "401" in msg or "Invalid" in msg or "key" in msg.lower():
                return False, "API Key 无效，请检查"
            if "timeout" in msg.lower() or "connect" in msg.lower():
                return False, "网络连接失败，请检查网络"
            return False, f"连接失败：{msg[:80]}"

    # ------------------------------------------------------------------ 对话
    def chat(
        self,
        messages: list[dict[str, str]],
        stream: bool = True,
    ) -> Generator[str, None, None]:
        """发送对话请求，流式返回回复片段。

        Args:
            messages: [{"role": "user"/"assistant"/"system", "content": "..."}]
            stream: 是否流式输出

        Yields:
            回复文本片段
        """
        if not self.is_configured:
            yield "[错误] 请先配置 API Key 和模型"
            return

        try:
            client = self._get_client()
            response = client.chat.completions.create(
                model=self._config.model,
                messages=messages,
                stream=stream,
                timeout=60,
            )
            if stream:
                for chunk in response:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta and delta.content:
                        yield delta.content
            else:
                content = response.choices[0].message.content
                if content:
                    yield content
        except Exception as e:
            msg = str(e)
            if "401" in msg or "Invalid" in msg:
                yield "[错误] API Key 无效，请检查配置"
            elif "429" in msg:
                yield "[错误] 请求频率过高，请稍后再试"
            elif "timeout" in msg.lower():
                yield "[错误] 请求超时，请重试"
            elif "context_length" in msg.lower() or "maximum context" in msg.lower():
                yield "[错误] 对话过长，请清空后重试"
            else:
                yield f"[错误] {msg[:120]}"

    # ------------------------------------------------------------------ 工具对话
    def chat_with_tools(
        self,
        messages: list[dict],
        tools: list[dict],
        tool_dispatcher,
        on_tool_call=None,
    ) -> Generator[str, None, None]:
        """带工具调用的对话。AI 可多轮调用工具，最终流式输出回复。

        Args:
            messages: 对话历史
            tools: OpenAI function calling 工具定义
            tool_dispatcher: 回调 (tool_name, args_json) -> result_str
            on_tool_call: 可选回调 (tool_name, args_json) -> None，用于 UI 提示

        Yields:
            最终回复的文本片段
        """
        if not self.is_configured:
            yield "[错误] 请先配置 API Key 和模型"
            return

        # 不支持 tools 的模型降级为普通对话
        if not self.supports_tools:
            yield from self.chat(messages)
            return

        try:
            client = self._get_client()

            working = list(messages)
            max_rounds = 5  # 防止无限循环
            final_resp = False

            for _ in range(max_rounds):
                resp = client.chat.completions.create(
                    model=self._config.model,
                    messages=working,
                    tools=tools,
                    stream=False,
                    timeout=60,
                )
                msg = resp.choices[0].message

                if not msg.tool_calls:
                    # 无 tool_call，直接输出（非流式结果）
                    if msg.content:
                        yield msg.content
                    final_resp = True
                    break

                # 有 tool_call，执行并追加到消息历史
                working.append({
                    "role": "assistant",
                    "content": msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            },
                        }
                        for tc in msg.tool_calls
                    ],
                })
                for tc in msg.tool_calls:
                    if on_tool_call:
                        try:
                            on_tool_call(tc.function.name, tc.function.arguments)
                        except Exception:
                            pass
                    try:
                        result = tool_dispatcher(tc.function.name, tc.function.arguments)
                    except Exception as e:
                        result = f"工具执行失败：{e}"
                    working.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })
            else:
                pass

            if not final_resp:
                response = client.chat.completions.create(
                    model=self._config.model,
                    messages=working,
                    stream=True,
                    timeout=60,
                )
                for chunk in response:
                    delta = chunk.choices[0].delta if chunk.choices else None
                    if delta and delta.content:
                        yield delta.content
        except Exception as e:
            msg = str(e)
            if "401" in msg or "Invalid" in msg:
                yield "[错误] API Key 无效，请检查配置"
            elif "429" in msg:
                yield "[错误] 请求频率过高，请稍后再试"
            elif "timeout" in msg.lower():
                yield "[错误] 请求超时，请重试"
            elif "tool" in msg.lower() and ("support" in msg.lower() or "not" in msg.lower()):
                # 模型不支持 tools，降级为普通对话
                yield from self.chat(messages)
            else:
                yield f"[错误] {msg[:120]}"