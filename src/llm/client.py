"""
LLM 客户端 - 兼容 OpenAI API 格式
支持: OpenAI / DeepSeek / 通义千问 / 智谱GLM / 本地 Ollama 等所有 OpenAI 兼容接口
"""
import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


class LLMJSONDecodeError(json.JSONDecodeError):
    """JSON 响应无法解析，附带原始响应以便上层决定是否缩小分块重试。"""

    def __init__(self, error: json.JSONDecodeError, raw: str):
        super().__init__(error.msg, error.doc, error.pos)
        self.raw = raw


class LLMClient:
    """
    通用 LLM 客户端
    通过修改 config/settings.py 中的 LLM_BASE_URL 和 LLM_API_KEY 切换供应商
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float = 0.1,
        max_tokens: int = 8192,
        timeout: int = 120,
        json_mode: bool = True,
    ):
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        # OpenAI 兼容接口的 JSON mode 能显著降低格式漂移；不支持时会自动回退。
        self.json_mode = json_mode
        self._client = self._build_client()

    def _build_client(self):
        """构建 openai 客户端实例"""
        try:
            from openai import OpenAI
            return OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.timeout,
            )
        except ImportError:
            raise ImportError("请安装 openai SDK: pip install openai")

    def chat(self, system_prompt: str, user_message: str, *, json_mode: bool = False) -> str:
        """发送对话请求，返回纯文本响应"""
        logger.info(f"调用 LLM [{self.model}], 输入约 {len(user_message)} 字符")
        kwargs = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = self._client.chat.completions.create(**kwargs)
        except Exception as e:
            # 部分 OpenAI 兼容服务/本地模型没有实现 response_format。格式模式只是
            # 增强项，不能因此让已有供应商不可用。
            status_code = getattr(e, "status_code", None)
            if not json_mode or status_code not in (400, 404, 422):
                raise
            logger.warning("LLM 不支持 JSON mode，回退到提示词约束: %s", e)
            kwargs.pop("response_format", None)
            response = self._client.chat.completions.create(**kwargs)

        content = response.choices[0].message.content or ""
        finish_reason = getattr(response.choices[0], "finish_reason", None)
        logger.info(
            "LLM 响应: %s 字符, finish_reason=%s",
            len(content),
            finish_reason or "unknown",
        )
        if finish_reason == "length":
            logger.warning("LLM 输出达到长度上限；调用方应缩小分块后重试")
        return content

    def chat_json(self, system_prompt: str, user_message: str) -> Any:
        """
        发送请求并解析 JSON 响应
        系统提示中应要求模型返回 JSON 格式
        """
        raw = self.chat(system_prompt, user_message, json_mode=self.json_mode)
        # 提取 ```json ... ``` 代码块中的内容
        raw = raw.strip()
        if raw.startswith("```"):
            lines = raw.split("\n")
            # 去掉首行 ```json 和末行 ```
            inner = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
            raw = "\n".join(inner)

        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}\n原始内容(前500字):\n{raw[:500]}")
            raise LLMJSONDecodeError(e, raw) from e
