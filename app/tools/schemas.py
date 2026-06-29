from typing import Any, Literal

from pydantic import BaseModel, Field


class GeneratedFile(BaseModel):
    path: str
    file_name: str
    file_type: str


class ActionDirective(BaseModel):
    action: Literal[
        "SESSION_REPLY",
        "PRIVATE_REPLY",
        "GROUP_PUSH",
        "SEND_FILE_TO_USER",
        "SEND_FILE_TO_GROUP",
        "NO_ACTION",
    ]
    message_type: Literal["text", "markdown", "file"]
    target_user_id: str | None = None
    target_conversation_id: str | None = None
    title: str | None = None
    content: str | None = None
    file_path: str | None = None
    file_name: str | None = None
    file_type: str | None = None
    at_user_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    ok: bool
    tool_name: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
    files: list[GeneratedFile] = Field(default_factory=list)
    suggested_actions: list[ActionDirective] = Field(default_factory=list)
    error_code: str | None = None
