from typing import Any, Protocol


class LLMChatClient(Protocol):
    def chat(
        self,
        *,
        messages: list[dict[str, str]],
        format_schema: dict[str, Any] | None = None,
    ) -> str:
        """Return assistant message content from a chat model."""
