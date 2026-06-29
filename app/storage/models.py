from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.sqlite import JSON
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    msg_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    conversation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    conversation_title: Mapped[str | None] = mapped_column(String(255))
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    sender_nick: Mapped[str | None] = mapped_column(String(255))
    msgtype: Mapped[str] = mapped_column(String(64), nullable=False)
    text_content: Mapped[str | None] = mapped_column(Text)
    raw_payload_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class SessionRecord(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "sender_staff_id",
            name="uq_sessions_conversation_sender",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    conversation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    session_webhook_redacted: Mapped[str | None] = mapped_column(Text)
    session_webhook_encrypted_or_raw_dev: Mapped[str | None] = mapped_column(Text)
    session_webhook_expired_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class MemoryTurn(Base):
    __tablename__ = "memory_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    conversation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    thread_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    user_text: Mapped[str] = mapped_column(Text, nullable=False)
    assistant_text: Mapped[str] = mapped_column(Text, nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(128), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_no: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    msg_id: Mapped[str | None] = mapped_column(String(128), index=True)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    intent: Mapped[str | None] = mapped_column(String(128))
    tool_name: Mapped[str | None] = mapped_column(String(128), index=True)
    tool_args_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    risk_level: Mapped[str | None] = mapped_column(String(64))
    need_confirmation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    result_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_no: Mapped[str | None] = mapped_column(String(128), index=True)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    conversation_id: Mapped[str | None] = mapped_column(String(255), index=True)
    action: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(128), index=True)
    input_summary_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    output_summary_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    success: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class DownloadFile(Base):
    __tablename__ = "download_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    packaged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_mtime_ns: Mapped[int] = mapped_column(Integer, nullable=False)
    download_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class DingTalkUserAuthorization(Base):
    __tablename__ = "dingtalk_user_authorizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    union_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    open_id: Mapped[str | None] = mapped_column(String(128), index=True)
    corp_id: Mapped[str | None] = mapped_column(String(128), index=True)
    scopes: Mapped[str] = mapped_column(Text, nullable=False)
    access_token_encrypted_or_raw_dev: Mapped[str] = mapped_column(Text, nullable=False)
    refresh_token_encrypted_or_raw_dev: Mapped[str] = mapped_column(Text, nullable=False)
    access_token_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    refresh_token_expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    last_authorized_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class DingTalkAuthState(Base):
    __tablename__ = "dingtalk_auth_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    state: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    target_user_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    scopes: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)


class ActivationCodeRequest(Base):
    __tablename__ = "activation_code_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_no: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    msg_id: Mapped[str | None] = mapped_column(String(128), index=True)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    open_conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    sender_nick: Mapped[str | None] = mapped_column(String(255))
    project_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    external_request_id: Mapped[str | None] = mapped_column(String(255), index=True)
    approval_url_redacted: Mapped[str | None] = mapped_column(Text)
    todo_tasks_json: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    notification_status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    result_summary_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class ActivationCallbackNonce(Base):
    __tablename__ = "activation_callback_nonces"
    __table_args__ = (
        UniqueConstraint("key_id", "nonce", name="uq_activation_callback_key_nonce"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    nonce: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PmgoTaskRequest(Base):
    __tablename__ = "pmgo_task_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    msg_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    conversation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    sender_nick: Mapped[str | None] = mapped_column(String(255))
    source_message_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_title: Mapped[str] = mapped_column(Text, nullable=False)
    message_attachments_json: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    project_candidates_json: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    project_id: Mapped[str | None] = mapped_column(String(128), index=True)
    project_name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    clarification_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pmgo_work_item_id: Mapped[str | None] = mapped_column(String(128), index=True)
    task_url: Mapped[str | None] = mapped_column(Text)
    result_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class PmgoTaskBatch(Base):
    __tablename__ = "pmgo_task_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_no: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    msg_id: Mapped[str] = mapped_column(String(128), unique=True, index=True, nullable=False)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    conversation_type: Mapped[str] = mapped_column(String(32), nullable=False)
    sender_staff_id: Mapped[str | None] = mapped_column(String(128), index=True)
    sender_nick: Mapped[str | None] = mapped_column(String(255))
    source_message_text: Mapped[str] = mapped_column(Text, nullable=False)
    project_id: Mapped[str | None] = mapped_column(String(128), index=True)
    project_name: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    clarification_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    split_items_json: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    confirmation_task_no: Mapped[str | None] = mapped_column(String(128), index=True)
    result_json: Mapped[dict[str, object] | None] = mapped_column(JSON)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )
