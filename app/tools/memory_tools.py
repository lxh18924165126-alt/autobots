from typing import Any

from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.tools.schemas import ToolResult


def forget_current_memory(
    _args: dict[str, Any],
    context: dict[str, Any],
    _settings: Settings,
) -> ToolResult:
    memory_service = context.get("memory_service")
    raw_payload = context.get("raw_payload")
    thread_id = str(context.get("thread_id") or "")
    if memory_service is None or not isinstance(raw_payload, dict) or not thread_id:
        return ToolResult(
            ok=False,
            tool_name="forget_current_memory",
            message="当前记忆服务不可用，暂时无法清除记忆。",
            error_code="MEMORY_SERVICE_UNAVAILABLE",
        )
    message = DingTalkIncomingMessage.model_validate(raw_payload)
    result = memory_service.delete_scope(message, thread_id=thread_id)
    short_term_deleted = int(result.get("short_term_deleted") or 0)
    long_term_deleted = bool(result.get("long_term_deleted"))
    suffix = "，长期记忆也已清除。" if long_term_deleted else "。"
    return ToolResult(
        ok=True,
        tool_name="forget_current_memory",
        message=f"已清除当前会话中你的短期记忆 {short_term_deleted} 条{suffix}",
        data={
            "short_term_deleted": short_term_deleted,
            "long_term_deleted": long_term_deleted,
        },
    )
