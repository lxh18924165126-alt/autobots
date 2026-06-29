from datetime import datetime, timezone
from typing import Any

from app.agent.orchestrator import AgentOrchestrator
from app.core.config import Settings
from app.core.redaction import redact_secret_value, redact_sensitive_payload
from app.dingtalk.models import DingTalkIncomingMessage
from app.storage.db import get_engine, init_database
from app.storage.repositories import MessageRepository, SessionRepository


def parse_incoming_message(payload: dict[str, Any]) -> DingTalkIncomingMessage:
    return DingTalkIncomingMessage.model_validate(payload)


def millis_to_datetime(value: int | None) -> datetime | None:
    if value is None:
        return None
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc)


def process_callback(
    payload: dict[str, Any],
    settings: Settings,
    orchestrator: AgentOrchestrator | None = None,
) -> dict[str, object]:
    message = parse_incoming_message(payload)
    init_database(settings)
    engine = get_engine(settings.database_url)

    with MessageRepository.session_scope(engine) as session:
        message_repository = MessageRepository(session)
        if message_repository.exists_msg_id(message.msg_id):
            return {"ok": True, "duplicate": True, "msg_id": message.msg_id}

        message_repository.save_message(
            msg_id=message.msg_id,
            conversation_id=message.conversation_id,
            conversation_type=message.conversation_type,
            conversation_title=message.conversation_title,
            sender_staff_id=message.sender_staff_id,
            sender_nick=message.sender_nick,
            msgtype=message.msgtype,
            text_content=message.text_content,
            raw_payload=redact_sensitive_payload(message.safe_raw_payload()),
        )
        SessionRepository(session).upsert_session(
            conversation_id=message.conversation_id,
            conversation_type=message.conversation_type,
            sender_staff_id=message.sender_staff_id,
            session_webhook_redacted=redact_secret_value(message.session_webhook),
            session_webhook_encrypted_or_raw_dev=message.session_webhook,
            session_webhook_expired_time=millis_to_datetime(message.session_webhook_expired_time),
        )

    if message.is_group_chat and not message.is_in_at_list:
        return {
            "ok": True,
            "ignored": True,
            "reason": "group_message_not_at_bot",
            "msg_id": message.msg_id,
        }

    if not message.is_text:
        return {
            "ok": True,
            "unsupported": True,
            "message": "第一版群聊仅支持文本指令；如需上传文件，请私聊机器人发送。",
            "msg_id": message.msg_id,
        }

    if not message.text_content.strip():
        instruction = (
            "请补充图片对应的文字指令"
            if message.message_attachments
            else "请提供指令内容"
        )
        return {
            "ok": True,
            "needs_instruction": True,
            "message": instruction,
            "msg_id": message.msg_id,
        }

    active_orchestrator = orchestrator or AgentOrchestrator()
    confirmation_handler = getattr(active_orchestrator, "handle_confirmation_message", None)
    if confirmation_handler is not None:
        confirmation_workflow = confirmation_handler(message)
        if confirmation_workflow is not None:
            return {
                "ok": True,
                "msg_id": message.msg_id,
                "workflow": redact_sensitive_payload(confirmation_workflow),
            }

    workflow = active_orchestrator.invoke(message)
    return {"ok": True, "msg_id": message.msg_id, "workflow": redact_sensitive_payload(workflow)}
