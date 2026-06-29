from typing import Any, Literal

from pydantic import BaseModel, Field


class ToolDefinition(BaseModel):
    name: str
    description: str
    type: Literal["python_function", "windows_command", "local_http"]
    risk_level: str
    enabled: bool = True
    timeout_seconds: int = 60
    args_schema: dict[str, dict[str, Any]] = Field(default_factory=dict)
    command_template: list[str] | None = None
    requires_confirmation: bool = False
    allow_any_group: bool = False
    response_target: Literal["current_session", "private", "group", "none"] | None = None
    response_format: Literal["text", "markdown"] | None = None
