import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings, reset_settings_cache
from app.main import create_app
from app.storage.db import get_engine, init_database
from app.storage.repositories import ActivationCodeRequestRepository, SessionRepository

SHANGHAI_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


class RecordingActionExecutor:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def execute(self, actions, state):
        self.calls.append({"actions": actions, "state": state})
        return [
            {
                "ok": True,
                "action": action.action,
                "target_user_id": action.target_user_id,
                "target_conversation_id": action.target_conversation_id,
                "content": action.content,
            }
            for action in actions
        ]


class FailingActionExecutor(RecordingActionExecutor):
    def __init__(self, failing_action: str) -> None:
        super().__init__()
        self.failing_action = failing_action

    def execute(self, actions, state):
        self.calls.append({"actions": actions, "state": state})
        if any(action.action == self.failing_action for action in actions):
            raise RuntimeError(f"{self.failing_action} failed")
        return [
            {
                "ok": True,
                "action": action.action,
                "target_user_id": action.target_user_id,
                "target_conversation_id": action.target_conversation_id,
                "content": action.content,
            }
            for action in actions
        ]


class RecordingWorkTodoClient:
    def __init__(self) -> None:
        self.complete_calls: list[dict] = []

    def complete_work_task(self, **kwargs):
        self.complete_calls.append(kwargs)
        return True


class FakeEnterpriseAccessTokenGetter:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        return "enterprise-token-1"


def _configure(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'bot.db'}")
    monkeypatch.setenv("WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("INSTALLER_BUILD_GIT_PULL_ENABLED", "false")
    monkeypatch.setenv("ACTIVATION_BACKEND_BASE_URL", "https://activation.example.com")
    monkeypatch.setenv("ACTIVATION_BACKEND_HMAC_KEY_ID", "bot-key")
    monkeypatch.setenv("ACTIVATION_BACKEND_HMAC_SECRET", "bot-secret")
    monkeypatch.setenv("ACTIVATION_CALLBACK_HMAC_KEY_ID", "backend-key")
    monkeypatch.setenv("ACTIVATION_CALLBACK_HMAC_SECRET", "backend-secret")
    monkeypatch.setenv("ACTIVATION_HMAC_TIME_WINDOW_SECONDS", "300")
    reset_settings_cache()


def _seed_request(
    request_no: str = "REQ-1",
    *,
    conversation_id: str = "cid-1",
    open_conversation_id: str = "open-cid-1",
) -> None:
    settings = get_settings()
    init_database(settings)
    engine = get_engine(settings.database_url)
    now = datetime(2026, 6, 16, 9, 30, tzinfo=SHANGHAI_TZ)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        ActivationCodeRequestRepository(session).create_request(
            request_no=request_no,
            msg_id="msg-1",
            conversation_id=conversation_id,
            open_conversation_id=open_conversation_id,
            sender_staff_id="applicant-1",
            sender_nick="申请人",
            project_name="项目A",
            reason="客户续费",
            quantity=2,
            applied_at=now,
            due_time=now,
            external_request_id="external-req-1",
            approval_url_redacted="https://activation.example.com/approval/REQ-1?token=***",
            todo_tasks=[
                {
                    "user_id": "huang-bin",
                    "display_name": "示例审批人 A",
                    "union_id": "union-huang-bin",
                    "task_id": "todo-task-1",
                    "source_id": "activation-approval-REQ-1-huang-bin",
                }
            ],
        )


def _seed_session_webhook(
    *,
    conversation_id: str = "cid-1",
    sender_staff_id: str = "applicant-1",
    session_webhook: str = "https://example.invalid/session-token",
) -> None:
    settings = get_settings()
    init_database(settings)
    engine = get_engine(settings.database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        SessionRepository(session).upsert_session(
            conversation_id=conversation_id,
            conversation_type="2",
            sender_staff_id=sender_staff_id,
            session_webhook_redacted="https://example.invalid/***",
            session_webhook_encrypted_or_raw_dev=session_webhook,
            session_webhook_expired_time=datetime.now(timezone.utc) + timedelta(hours=1),
        )


def _signed_post(client: TestClient, payload: dict, *, nonce: str = "nonce-1"):
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    timestamp = str(int(datetime.now(timezone.utc).timestamp()))
    body_hash = hashlib.sha256(body).hexdigest()
    signing_string = "\n".join(
        ["POST", "/activation-code/approval-result", timestamp, nonce, body_hash]
    )
    signature = hmac.new(
        b"backend-secret",
        signing_string.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return client.post(
        "/activation-code/approval-result",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Yuxi-Key-Id": "backend-key",
            "X-Yuxi-Timestamp": timestamp,
            "X-Yuxi-Nonce": nonce,
            "X-Yuxi-Signature": signature,
        },
    )


def test_approval_result_rejects_invalid_hmac(monkeypatch, tmp_path):
    _configure(monkeypatch, tmp_path)
    _seed_request()
    app = create_app()
    app.state.activation_action_executor = RecordingActionExecutor()

    with TestClient(app) as client:
        timestamp = str(int(datetime.now(timezone.utc).timestamp()))
        response = client.post(
            "/activation-code/approval-result",
            json={"request_no": "REQ-1", "status": "approved"},
            headers={
                "X-Yuxi-Key-Id": "backend-key",
                "X-Yuxi-Timestamp": timestamp,
                "X-Yuxi-Nonce": "nonce-bad",
                "X-Yuxi-Signature": "bad-signature",
            },
        )

    assert response.status_code == 401
    assert response.json()["reason"] == "invalid_hmac"
    assert app.state.activation_action_executor.calls == []


def test_approval_result_rejects_replayed_nonce(monkeypatch, tmp_path):
    _configure(monkeypatch, tmp_path)
    _seed_request()
    app = create_app()
    app.state.activation_action_executor = RecordingActionExecutor()
    payload = {
        "request_no": "REQ-1",
        "status": "approved",
        "activation_codes": ["FULL-CODE-1"],
    }

    with TestClient(app) as client:
        first = _signed_post(client, payload, nonce="nonce-replay")
        second = _signed_post(client, payload, nonce="nonce-replay")

    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["reason"] == "nonce_replayed"
    assert len(app.state.activation_action_executor.calls) == 2


def test_approved_callback_notifies_group_and_private_without_group_code_leak(
    monkeypatch,
    tmp_path,
):
    _configure(monkeypatch, tmp_path)
    _seed_request()
    executor = RecordingActionExecutor()
    todo_client = RecordingWorkTodoClient()
    token_getter = FakeEnterpriseAccessTokenGetter()
    app = create_app()
    app.state.activation_action_executor = executor
    app.state.activation_todo_client = todo_client
    app.state.activation_enterprise_access_token_getter = token_getter
    payload = {
        "request_no": "REQ-1",
        "status": "approved",
        "activation_codes": ["FULL-CODE-1", "FULL-CODE-2"],
        "result_summary": "已生成 2 个激活码",
    }

    with TestClient(app) as client:
        response = _signed_post(client, payload, nonce="nonce-approved")
        duplicate = _signed_post(client, payload, nonce="nonce-approved-2")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert len(executor.calls) == 2
    private_actions = executor.calls[0]["actions"]
    group_actions = executor.calls[1]["actions"]
    assert [action.action for action in private_actions] == ["PRIVATE_REPLY"]
    assert [action.action for action in group_actions] == ["GROUP_PUSH"]
    assert private_actions[0].target_user_id == "applicant-1"
    assert "FULL-CODE-1" in private_actions[0].content
    assert "FULL-CODE-2" in private_actions[0].content
    assert group_actions[0].target_conversation_id == "open-cid-1"
    assert group_actions[0].at_user_ids == ["applicant-1"]
    assert "已私聊发放" in group_actions[0].content
    assert "FULL-CODE-1" not in group_actions[0].content
    assert todo_client.complete_calls == [
        {
            "access_token": "enterprise-token-1",
            "union_id": "union-huang-bin",
            "task_id": "todo-task-1",
        }
    ]
    assert token_getter.calls == 1

    engine = get_engine(get_settings().database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no("REQ-1")
        assert stored.status == "APPROVED"
        assert stored.notification_status == "SENT"
        assert "FULL-CODE-1" not in str(stored.result_summary_json)
        assert stored.todo_tasks_json[0]["completed"] is True
        assert stored.todo_tasks_json[0]["completed_status"] == "DONE"


def test_approved_callback_uses_session_reply_to_at_applicant_when_available(
    monkeypatch,
    tmp_path,
):
    _configure(monkeypatch, tmp_path)
    _seed_request(request_no="REQ-SESSION-AT")
    _seed_session_webhook()
    executor = RecordingActionExecutor()
    app = create_app()
    app.state.activation_action_executor = executor
    app.state.activation_todo_client = RecordingWorkTodoClient()
    app.state.activation_enterprise_access_token_getter = FakeEnterpriseAccessTokenGetter()
    payload = {
        "request_no": "REQ-SESSION-AT",
        "status": "approved",
        "activation_codes": ["FULL-CODE-1"],
    }

    with TestClient(app) as client:
        response = _signed_post(client, payload, nonce="nonce-session-at")

    assert response.status_code == 200
    assert len(executor.calls) == 2
    group_actions = executor.calls[1]["actions"]
    assert [action.action for action in group_actions] == ["SESSION_REPLY"]
    assert group_actions[0].at_user_ids == ["applicant-1"]
    assert "FULL-CODE-1" not in group_actions[0].content
    assert executor.calls[1]["state"]["session_webhook"] == "https://example.invalid/session-token"


def test_approved_callback_private_failure_does_not_send_group(monkeypatch, tmp_path):
    _configure(monkeypatch, tmp_path)
    _seed_request(request_no="REQ-PRIVATE-FAIL")
    executor = FailingActionExecutor("PRIVATE_REPLY")
    app = create_app()
    app.state.activation_action_executor = executor
    payload = {
        "request_no": "REQ-PRIVATE-FAIL",
        "status": "approved",
        "activation_codes": ["FULL-CODE-1"],
    }

    with TestClient(app) as client:
        response = _signed_post(client, payload, nonce="nonce-private-fail")

    assert response.status_code == 500
    assert response.json()["reason"] == "private_notification_failed"
    assert len(executor.calls) == 1
    assert [action.action for action in executor.calls[0]["actions"]] == ["PRIVATE_REPLY"]

    engine = get_engine(get_settings().database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no("REQ-PRIVATE-FAIL")
        assert stored.status == "APPROVED"
        assert stored.notification_status == "FAILED"


def test_approved_callback_group_failure_retries_without_duplicate_private(
    monkeypatch,
    tmp_path,
):
    _configure(monkeypatch, tmp_path)
    _seed_request(request_no="REQ-GROUP-FAIL")
    failing_executor = FailingActionExecutor("GROUP_PUSH")
    app = create_app()
    app.state.activation_action_executor = failing_executor
    payload = {
        "request_no": "REQ-GROUP-FAIL",
        "status": "approved",
        "activation_codes": ["FULL-CODE-1"],
    }

    with TestClient(app) as client:
        first = _signed_post(client, payload, nonce="nonce-group-fail")

    assert first.status_code == 500
    assert [call["actions"][0].action for call in failing_executor.calls] == [
        "PRIVATE_REPLY",
        "GROUP_PUSH",
    ]
    engine = get_engine(get_settings().database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no("REQ-GROUP-FAIL")
        assert stored.status == "APPROVED"
        assert stored.notification_status == "PRIVATE_SENT"

    retry_executor = RecordingActionExecutor()
    app.state.activation_action_executor = retry_executor
    with TestClient(app) as client:
        retry = _signed_post(client, payload, nonce="nonce-group-retry")

    assert retry.status_code == 200
    assert len(retry_executor.calls) == 1
    assert [action.action for action in retry_executor.calls[0]["actions"]] == ["GROUP_PUSH"]


def test_approved_callback_for_private_request_sends_private_only(monkeypatch, tmp_path):
    _configure(monkeypatch, tmp_path)
    _seed_request(
        request_no="REQ-PRIVATE-APPROVED",
        conversation_id="private-cid-1",
        open_conversation_id="",
    )
    executor = RecordingActionExecutor()
    app = create_app()
    app.state.activation_action_executor = executor
    payload = {
        "request_no": "REQ-PRIVATE-APPROVED",
        "status": "approved",
        "activation_codes": ["FULL-CODE-1"],
    }

    with TestClient(app) as client:
        response = _signed_post(client, payload, nonce="nonce-private-approved")
        duplicate = _signed_post(client, payload, nonce="nonce-private-approved-2")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert len(executor.calls) == 1
    actions = executor.calls[0]["actions"]
    assert [action.action for action in actions] == ["PRIVATE_REPLY"]
    assert actions[0].target_user_id == "applicant-1"
    assert "FULL-CODE-1" in actions[0].content

    engine = get_engine(get_settings().database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no(
            "REQ-PRIVATE-APPROVED"
        )
        assert stored.status == "APPROVED"
        assert stored.notification_status == "SENT"


def test_rejected_callback_notifies_group_with_reason(monkeypatch, tmp_path):
    _configure(monkeypatch, tmp_path)
    _seed_request(request_no="REQ-2")
    executor = RecordingActionExecutor()
    todo_client = RecordingWorkTodoClient()
    app = create_app()
    app.state.activation_action_executor = executor
    app.state.activation_todo_client = todo_client
    app.state.activation_enterprise_access_token_getter = FakeEnterpriseAccessTokenGetter()
    payload = {
        "request_no": "REQ-2",
        "status": "rejected",
        "reject_reason": "项目不符合发放条件",
    }

    with TestClient(app) as client:
        response = _signed_post(client, payload, nonce="nonce-rejected")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert len(executor.calls) == 1
    actions = executor.calls[0]["actions"]
    assert [action.action for action in actions] == ["GROUP_PUSH"]
    assert actions[0].target_conversation_id == "open-cid-1"
    assert "项目不符合发放条件" in actions[0].content
    assert todo_client.complete_calls == [
        {
            "access_token": "enterprise-token-1",
            "union_id": "union-huang-bin",
            "task_id": "todo-task-1",
        }
    ]

    engine = get_engine(get_settings().database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no("REQ-2")
        assert stored.status == "REJECTED"
        assert stored.notification_status == "SENT"
        assert stored.todo_tasks_json[0]["completed"] is True
        assert stored.todo_tasks_json[0]["completed_status"] == "DONE"


def test_rejected_callback_for_private_request_sends_private_reason(monkeypatch, tmp_path):
    _configure(monkeypatch, tmp_path)
    _seed_request(
        request_no="REQ-PRIVATE-REJECTED",
        conversation_id="private-cid-1",
        open_conversation_id="",
    )
    executor = RecordingActionExecutor()
    app = create_app()
    app.state.activation_action_executor = executor
    payload = {
        "request_no": "REQ-PRIVATE-REJECTED",
        "status": "rejected",
        "reject_reason": "项目不符合发放条件",
    }

    with TestClient(app) as client:
        response = _signed_post(client, payload, nonce="nonce-private-rejected")

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert len(executor.calls) == 1
    actions = executor.calls[0]["actions"]
    assert [action.action for action in actions] == ["PRIVATE_REPLY"]
    assert actions[0].target_user_id == "applicant-1"
    assert "项目不符合发放条件" in actions[0].content

    engine = get_engine(get_settings().database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no(
            "REQ-PRIVATE-REJECTED"
        )
        assert stored.status == "REJECTED"
        assert stored.notification_status == "SENT"
