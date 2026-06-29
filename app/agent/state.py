from typing import Any, TypedDict

from app.dingtalk.models import DingTalkIncomingMessage
from app.llm.schemas import PlanResponse
from app.policy.models import PolicyDecision
from app.tools.schemas import ActionDirective, ToolResult


class AgentState(TypedDict, total=False):
    message: DingTalkIncomingMessage | None
    user_id: str | None
    conversation_id: str | None
    conversation_type: str | None
    conversation_title: str | None
    open_conversation_id: str | None
    group_settings: dict[str, Any]
    session_webhook: str | None
    session_webhook_expired_time: int | None
    thread_id: str
    text: str
    dingtalk_attachments: list[dict[str, Any]]
    message_attachments: list[dict[str, Any]]
    available_tools: list[dict[str, Any]]
    memory_scope: Any
    memory_context: Any
    memory_write_decision: Any
    plan: PlanResponse | None
    policy_decision: PolicyDecision | None
    tool_result: ToolResult | None
    actions: list[ActionDirective]
    final_reply: str | None
    error_code: str | None
    error_message: str | None
    task_no: str | None
    need_confirmation: bool
    audit_events: list[dict[str, Any]]
    confirmation_status: str | None
    sent_actions: list[dict[str, Any]]
