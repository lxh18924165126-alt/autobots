from typing import Any

import httpx

from app.core.errors import ExternalServiceError


class OllamaError(ExternalServiceError):
    pass


class OllamaClient:
    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        fallback_model: str | None = None,
        timeout_seconds: int = 120,
        temperature: float = 0.1,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.fallback_model = fallback_model
        self.timeout_seconds = timeout_seconds
        self.temperature = temperature
        self.http_client = http_client or httpx.Client(timeout=timeout_seconds)

    def chat(
        self,
        *,
        messages: list[dict[str, str]],
        format_schema: dict[str, Any] | None = None,
    ) -> str:
        try:
            return self._chat_with_model(
                model=self.model,
                messages=messages,
                format_schema=format_schema,
            )
        except Exception as primary_exc:
            if not self.fallback_model or self.fallback_model == self.model:
                raise self._to_ollama_error(primary_exc) from primary_exc
            try:
                return self._chat_with_model(
                    model=self.fallback_model,
                    messages=messages,
                    format_schema=format_schema,
                )
            except Exception as fallback_exc:
                raise self._to_ollama_error(fallback_exc) from fallback_exc

    def _chat_with_model(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        format_schema: dict[str, Any] | None,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        if format_schema is not None:
            payload["format"] = format_schema

        response = self.http_client.post(
            f"{self.base_url}/api/chat",
            json=payload,
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        content = data.get("message", {}).get("content")
        if not isinstance(content, str):
            raise OllamaError(
                code="OLLAMA_RESPONSE_ERROR",
                message="Ollama 响应缺少 message.content",
            )
        return content

    @staticmethod
    def _to_ollama_error(exc: Exception) -> OllamaError:
        if isinstance(exc, OllamaError):
            return exc
        if isinstance(exc, httpx.HTTPStatusError):
            return OllamaError(
                code="OLLAMA_HTTP_ERROR",
                message="Ollama 请求失败",
                details={"status_code": exc.response.status_code},
            )
        return OllamaError(code="OLLAMA_ERROR", message="Ollama 请求异常")
