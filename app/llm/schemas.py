from typing import Any, Literal

from pydantic import BaseModel, Field

PlanIntent = Literal[
    "chat",
    "run_tool",
    "ask_clarification",
    "require_confirmation",
    "reject",
    "no_action",
]
RiskLevel = Literal["L0", "L1", "L2", "L3", "L4"]
ResponseTarget = Literal["current_session", "private", "group", "none"]
ResponseFormat = Literal["text", "markdown"]


class PlanResponse(BaseModel):
    intent: PlanIntent
    confidence: float = Field(ge=0, le=1)
    user_message_summary: str
    tool_name: str | None = None
    tool_args: dict[str, Any] = Field(default_factory=dict)
    risk_level: RiskLevel
    need_confirmation: bool
    confirmation_text: str | None = None
    response_target: ResponseTarget
    response_format: ResponseFormat
    reply_text: str | None = None
    reasoning_summary: str
