from typing import Any

from pydantic import BaseModel, Field


class PolicyDecision(BaseModel):
    allowed: bool
    reason: str
    require_confirmation: bool
    denied_code: str | None = None
    sanitized_tool_args: dict[str, Any] = Field(default_factory=dict)
