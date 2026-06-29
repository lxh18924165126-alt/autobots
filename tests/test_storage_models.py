from datetime import datetime, timezone

from sqlalchemy import inspect

from app.core.config import Settings
from app.storage.db import check_database, get_engine, init_database
from app.storage.models import (
    ActivationCallbackNonce,
    ActivationCodeRequest,
    AuditLog,
    DingTalkAuthState,
    DingTalkUserAuthorization,
    MemoryTurn,
    Message,
    SessionRecord,
    Task,
)
from app.storage.repositories import (
    ActivationCallbackNonceRepository,
    ActivationCodeRequestRepository,
    AuditLogRepository,
    DingTalkAuthStateRepository,
    DingTalkUserAuthorizationRepository,
    MemoryTurnRepository,
    MessageRepository,
    SessionRepository,
    TaskRepository,
)


def test_init_database_creates_required_tables(tmp_path):
    database_url = f"sqlite:///{tmp_path / 'bot.db'}"
    settings = Settings(
        _env_file=None,
        database_url=database_url,
        workspace_dir=str(tmp_path / "workspace"),
    )

    db_path = init_database(settings)
    engine = get_engine(database_url)

    assert db_path == tmp_path / "bot.db"
    assert check_database(database_url)["ok"] is True
    assert {
        "messages",
        "sessions",
        "tasks",
        "audit_logs",
        "download_files",
        "dingtalk_user_authorizations",
        "dingtalk_auth_states",
        "activation_code_requests",
        "activation_callback_nonces",
        "memory_turns",
    }.issubset(set(inspect(engine).get_table_names()))


def test_approval_todo_settings_defaults(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))

    assert settings.dingtalk_corp_id == ""
    assert settings.dingtalk_todo_auth_scopes == "Todo.Todo.Write,Contact.User.Read"
    assert (
        settings.dingtalk_open_auth_sdk_url
        == "https://cdn.jsdelivr.net/npm/dingtalk-design-libs@0.2.0/biz/openAuth/+esm"
    )
    assert settings.approval_todo_target_user_ids == (
        "example_approver_userid_a,example_approver_userid_b"
    )
    assert settings.approval_todo_subject == "私聊审批测试"
    assert settings.approval_todo_due_days == 1
    assert settings.approval_todo_auth_state_ttl_seconds == 600
    assert settings.activation_backend_base_url == ""
    assert settings.activation_backend_hmac_key_id == ""
    assert settings.activation_backend_hmac_secret == ""
    assert settings.activation_callback_hmac_key_id == ""
    assert settings.activation_callback_hmac_secret == ""
    assert (
        settings.activation_approval_user_ids
        == "example_approver_userid_a,example_approver_userid_b"
    )
    assert settings.activation_approval_display_names == "示例审批人 A,示例审批人 B"
    assert settings.activation_default_valid_days == 365 * 30
    assert settings.activation_hmac_time_window_seconds == 300
    assert settings.memory_enabled is True
    assert settings.memory_short_term_enabled is True
    assert settings.memory_long_term_provider == "none"
    assert settings.memory_max_context_turns == 5
    assert settings.memory_top_k == 5


def test_memory_turn_repository_isolates_by_conversation_and_sender(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    MemoryTurn.metadata.create_all(engine)

    with MemoryTurnRepository.session_scope(engine) as session:
        repository = MemoryTurnRepository(session)
        repository.create_turn(
            conversation_id="group-a",
            conversation_type="2",
            sender_staff_id="user-2",
            thread_id="group-a:user-2",
            user_text="我喜欢 Markdown",
            assistant_text="已记录",
            tool_name="small_talk_chat",
        )
        repository.create_turn(
            conversation_id="group-a",
            conversation_type="2",
            sender_staff_id="user-3",
            thread_id="group-a:user-3",
            user_text="我喜欢 Excel",
            assistant_text="已记录",
            tool_name="small_talk_chat",
        )

        turns = repository.list_recent(
            conversation_id="group-a",
            sender_staff_id="user-2",
            limit=5,
        )

        assert [turn.user_text for turn in turns] == ["我喜欢 Markdown"]


def test_message_repository_saves_message_and_detects_duplicate_msg_id(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    Message.metadata.create_all(engine)

    with MessageRepository.session_scope(engine) as session:
        repository = MessageRepository(session)
        message = repository.save_message(
            msg_id="msg-1",
            conversation_id="cid-1",
            conversation_type="2",
            conversation_title="测试群",
            sender_staff_id="user-1",
            sender_nick="张三",
            msgtype="text",
            text_content="查一下系统状态",
            raw_payload={"msgId": "msg-1"},
        )

        assert message.id is not None
        assert repository.exists_msg_id("msg-1") is True
        assert repository.exists_msg_id("msg-missing") is False
        assert repository.get_by_msg_id("msg-1").text_content == "查一下系统状态"


def test_session_repository_upserts_by_conversation_and_sender(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    SessionRecord.metadata.create_all(engine)
    expires_at = datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc)

    with SessionRepository.session_scope(engine) as session:
        repository = SessionRepository(session)
        created = repository.upsert_session(
            conversation_id="cid-1",
            conversation_type="2",
            sender_staff_id="user-1",
            session_webhook_redacted="https://example.invalid/***",
            session_webhook_encrypted_or_raw_dev="https://example.invalid/session-1",
            session_webhook_expired_time=expires_at,
        )
        updated = repository.upsert_session(
            conversation_id="cid-1",
            conversation_type="2",
            sender_staff_id="user-1",
            session_webhook_redacted="https://example.invalid/updated/***",
            session_webhook_encrypted_or_raw_dev="https://example.invalid/session-2",
            session_webhook_expired_time=expires_at,
        )

        assert created.id == updated.id
        assert updated.session_webhook_redacted == "https://example.invalid/updated/***"
        stored_session = repository.get_session("cid-1", "user-1")
        assert stored_session.session_webhook_encrypted_or_raw_dev.endswith("session-2")


def test_task_and_audit_log_repositories_create_minimal_records(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    Task.metadata.create_all(engine)
    AuditLog.metadata.create_all(engine)

    with TaskRepository.session_scope(engine) as session:
        task_repository = TaskRepository(session)
        audit_repository = AuditLogRepository(session)

        task = task_repository.create_task(
            task_no="task-1",
            msg_id="msg-1",
            conversation_id="cid-1",
            sender_staff_id="user-1",
            status="completed",
            intent="system_status",
            tool_name="system_status",
            tool_args={"detail": True},
            risk_level="low",
            need_confirmation=False,
        )
        task_repository.update_result("task-1", result={"ok": True}, status="completed")
        audit_log = audit_repository.create_log(
            task_no="task-1",
            sender_staff_id="user-1",
            conversation_id="cid-1",
            action="tool.execute",
            tool_name="system_status",
            input_summary={"tool": "system_status"},
            output_summary={"ok": True},
            success=True,
        )

        assert task.id is not None
        assert task_repository.get_by_task_no("task-1").result_json == {"ok": True}
        assert audit_log.id is not None
        assert audit_repository.list_by_task_no("task-1")[0].success is True


def test_dingtalk_user_authorization_repository_upserts_by_user_id(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    DingTalkUserAuthorization.metadata.create_all(engine)
    access_expires_at = datetime(2026, 6, 8, 13, 0, tzinfo=timezone.utc)
    refresh_expires_at = datetime(2026, 7, 8, 13, 0, tzinfo=timezone.utc)

    with DingTalkUserAuthorizationRepository.session_scope(engine) as session:
        repository = DingTalkUserAuthorizationRepository(session)
        created = repository.upsert_authorization(
            user_id="user-1",
            union_id="union-1",
            open_id="open-1",
            corp_id="corp-1",
            scopes="Todo.Todo.Write,Contact.User.Read",
            access_token="access-1",
            refresh_token="refresh-1",
            access_token_expires_at=access_expires_at,
            refresh_token_expires_at=refresh_expires_at,
            last_authorized_at=access_expires_at,
        )
        updated = repository.upsert_authorization(
            user_id="user-1",
            union_id="union-1-updated",
            open_id="open-1-updated",
            corp_id="corp-1",
            scopes="Todo.Todo.Write",
            access_token="access-2",
            refresh_token="refresh-2",
            access_token_expires_at=access_expires_at,
            refresh_token_expires_at=refresh_expires_at,
            last_authorized_at=access_expires_at,
        )

        assert created.id == updated.id
        stored = repository.get_by_user_id("user-1")
        assert stored.union_id == "union-1-updated"
        assert stored.access_token_encrypted_or_raw_dev == "access-2"
        assert repository.get_by_user_id("missing-user") is None


def test_dingtalk_auth_state_repository_tracks_lifecycle(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    DingTalkAuthState.metadata.create_all(engine)
    now = datetime(2026, 6, 8, 12, 0, tzinfo=timezone.utc)
    expires_at = datetime(2026, 6, 8, 12, 10, tzinfo=timezone.utc)

    with DingTalkAuthStateRepository.session_scope(engine) as session:
        repository = DingTalkAuthStateRepository(session)
        created = repository.create_state(
            state="state-1",
            target_user_id="user-1",
            scopes="Todo.Todo.Write,Contact.User.Read",
            expires_at=expires_at,
        )

        assert created.status == "PENDING"
        assert repository.get_state("state-1").target_user_id == "user-1"
        assert repository.is_expired(created, now) is False
        assert repository.is_expired(created, datetime(2026, 6, 8, 12, 11, tzinfo=timezone.utc))

        used = repository.mark_used("state-1", used_at=now)
        assert used.status == "USED"
        assert used.used_at == now

        failed = repository.create_state(
            state="state-2",
            target_user_id="user-2",
            scopes="Todo.Todo.Write",
            expires_at=expires_at,
        )
        repository.mark_failed("state-2", error_message="union mismatch")

        assert failed.status == "FAILED"
        assert failed.error_message == "union mismatch"


def test_activation_code_request_repository_persists_safe_approval_metadata(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    ActivationCodeRequest.metadata.create_all(engine)
    applied_at = datetime(2026, 6, 16, 9, 30, tzinfo=timezone.utc)
    due_time = datetime(2026, 6, 16, 10, 0, tzinfo=timezone.utc)

    with ActivationCodeRequestRepository.session_scope(engine) as session:
        repository = ActivationCodeRequestRepository(session)
        created = repository.create_request(
            request_no="REQ-1",
            msg_id="msg-1",
            conversation_id="cid-1",
            open_conversation_id="open-cid-1",
            sender_staff_id="user-1",
            sender_nick="张三",
            project_name="项目A",
            reason="客户续费",
            quantity=2,
            applied_at=applied_at,
            due_time=due_time,
            external_request_id="external-1",
            approval_url_redacted="https://activation.example.com/approval/REQ-1?token=***",
            todo_tasks=[
                {
                    "task_id": "todo-task-1",
                    "source_id": "activation-approval-REQ-1-huang-bin",
                    "user_id": "huang-bin",
                }
            ],
        )
        repository.mark_approved(
            "REQ-1",
            notification_status="SENT",
            result_summary={"code_count": 2},
        )

        stored = repository.get_by_request_no("REQ-1")
        assert created.id == stored.id
        assert stored.msg_id == "msg-1"
        assert stored.open_conversation_id == "open-cid-1"
        assert stored.sender_nick == "张三"
        assert stored.project_name == "项目A"
        assert stored.reason == "客户续费"
        assert stored.quantity == 2
        assert stored.external_request_id == "external-1"
        assert stored.approval_url_redacted.endswith("token=***")
        assert stored.todo_tasks_json[0]["task_id"] == "todo-task-1"
        assert stored.status == "APPROVED"
        assert stored.notification_status == "SENT"
        assert stored.result_summary_json == {"code_count": 2}
        assert "FULL-ACTIVATION-CODE" not in str(stored.result_summary_json)


def test_activation_callback_nonce_repository_rejects_replay(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'bot.db'}")
    ActivationCallbackNonce.metadata.create_all(engine)
    seen_at = datetime(2026, 6, 16, 9, 30, tzinfo=timezone.utc)

    with ActivationCallbackNonceRepository.session_scope(engine) as session:
        repository = ActivationCallbackNonceRepository(session)
        assert repository.record_nonce("backend-key", "nonce-1", seen_at=seen_at) is True
        assert repository.record_nonce("backend-key", "nonce-1", seen_at=seen_at) is False
        assert repository.record_nonce("backend-key", "nonce-2", seen_at=seen_at) is True
