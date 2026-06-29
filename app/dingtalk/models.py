from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DingTalkTextContent(BaseModel):
    content: str = ""


class DingTalkMessageAttachment(BaseModel):
    kind: Literal["image"] = "image"
    source_attachment_id: str
    file_name: str
    download_code: str = Field(repr=False)
    content_type: str | None = None


class DingTalkIncomingMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="allow")

    msg_id: str = Field(alias="msgId")
    conversation_id: str = Field(alias="conversationId")
    conversation_type: Literal["1", "2"] = Field(alias="conversationType")
    conversation_title: str | None = Field(default=None, alias="conversationTitle")
    sender_staff_id: str | None = Field(default=None, alias="senderStaffId")
    sender_nick: str | None = Field(default=None, alias="senderNick")
    is_in_at_list: bool = Field(default=False, alias="isInAtList")
    session_webhook: str | None = Field(default=None, alias="sessionWebhook")
    session_webhook_expired_time: int | None = Field(
        default=None,
        alias="sessionWebhookExpiredTime",
    )
    msgtype: str = "text"
    text: DingTalkTextContent | None = None
    content: dict[str, Any] | None = None
    raw: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def keep_raw_payload(cls, data: Any) -> Any:
        if isinstance(data, dict) and "raw" not in data:
            raw_payload = dict(data)
            updated = dict(data)
            updated["raw"] = raw_payload
            return updated
        return data

    @property
    def is_group_chat(self) -> bool:
        return self.conversation_type == "2"

    @property
    def is_private_chat(self) -> bool:
        return self.conversation_type == "1"

    @property
    def is_text(self) -> bool:
        return self.msgtype in {"text", "richText"}

    @property
    def text_content(self) -> str:
        if self.msgtype == "richText":
            return self._rich_text_content()
        return "" if self.text is None else self.text.content

    @property
    def normalized_text(self) -> str:
        return self.text_content.strip()

    @property
    def message_attachments(self) -> list[DingTalkMessageAttachment]:
        if self.msgtype != "richText":
            return []
        attachments: list[DingTalkMessageAttachment] = []
        for index, item in enumerate(self._rich_text_items()):
            if not isinstance(item, dict) or item.get("type") != "picture":
                continue
            download_code = item.get("downloadCode") or item.get("pictureDownloadCode")
            if not download_code:
                continue
            source_attachment_id = str(
                item.get("sourceAttachmentId")
                or item.get("mediaId")
                or f"{self.msg_id}:{index}"
            )
            attachments.append(
                DingTalkMessageAttachment(
                    source_attachment_id=source_attachment_id,
                    file_name=str(item.get("fileName") or f"{source_attachment_id}.jpg"),
                    download_code=str(download_code),
                    content_type=str(item.get("contentType") or "") or None,
                )
            )
        return attachments

    @property
    def should_enter_workflow(self) -> bool:
        if not self.is_text:
            return False
        if not self.normalized_text:
            return False
        if self.is_group_chat:
            return self.is_in_at_list
        return self.is_private_chat

    def raw_payload(self) -> dict[str, Any]:
        return self.raw

    def safe_raw_payload(self) -> dict[str, Any]:
        return _redact_download_codes(self.raw)

    def _rich_text_content(self) -> str:
        parts: list[str] = []
        for item in self._rich_text_items():
            if not isinstance(item, dict) or item.get("type") == "picture":
                continue
            value = item.get("text")
            if value is None:
                value = item.get("content")
            if value is not None:
                parts.append(str(value))
        return "".join(parts).strip()

    def _rich_text_items(self) -> list[Any]:
        candidates = []
        if isinstance(self.content, dict):
            candidates.append(self.content.get("richText"))
        if isinstance(self.raw, dict):
            raw_content = self.raw.get("content")
            if isinstance(raw_content, dict):
                candidates.append(raw_content.get("richText"))
            candidates.append(self.raw.get("richText"))
        for candidate in candidates:
            if isinstance(candidate, list):
                return candidate
        return []


def _redact_download_codes(value: Any) -> Any:
    if isinstance(value, dict):
        redacted: dict[str, Any] = {}
        for key, item in value.items():
            if key in {"downloadCode", "pictureDownloadCode", "downloadUrl"}:
                redacted[key] = "***"
            else:
                redacted[key] = _redact_download_codes(item)
        return redacted
    if isinstance(value, list):
        return [_redact_download_codes(item) for item in value]
    return value
