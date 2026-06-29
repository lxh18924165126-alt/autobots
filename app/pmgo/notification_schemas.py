from typing import Any

from pydantic import AliasChoices, BaseModel, Field, HttpUrl, field_validator


class TaskAssignmentNotificationRequest(BaseModel):
    recipients: list[str] = Field(
        min_length=1,
        max_length=100,
        validation_alias=AliasChoices("recipients", "recipientDingtalkUserIds"),
    )
    task_no: str = Field(
        min_length=1,
        max_length=100,
        validation_alias=AliasChoices("task_no", "taskNo"),
    )
    title: str = Field(
        min_length=1,
        max_length=200,
        validation_alias=AliasChoices("title", "taskTitle"),
    )
    project_name: str = Field(
        min_length=1,
        max_length=200,
        validation_alias=AliasChoices("project_name", "projectName"),
    )
    creator_name: str = Field(
        min_length=1,
        max_length=100,
        validation_alias=AliasChoices("creator_name", "creatorName"),
    )
    task_url: HttpUrl = Field(validation_alias=AliasChoices("task_url", "taskUrl"))

    @field_validator("recipients")
    @classmethod
    def normalize_recipients(cls, recipients: list[str]) -> list[str]:
        normalized = [recipient.strip() for recipient in recipients]
        if any(not recipient for recipient in normalized):
            raise ValueError("recipients must not contain blank user ids")
        return normalized

    @field_validator("task_no", "title", "project_name", "creator_name")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("field must not be blank")
        return normalized


class TaskAssignmentNotificationSendResult(BaseModel):
    target_user_id: str
    ok: bool
    dry_run: bool = False
    action: str = "PRIVATE_REPLY"
    code: str | None = None
    message: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class TaskAssignmentNotificationResponse(BaseModel):
    ok: bool
    dry_run: bool
    total: int
    succeeded: int
    failed: int
    results: list[TaskAssignmentNotificationSendResult]
