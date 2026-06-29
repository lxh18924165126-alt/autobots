from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.core.config import get_settings, reset_settings_cache
from app.dingtalk.errors import DingTalkApiError
from app.main import create_app
from app.storage.db import get_engine, init_database
from app.storage.repositories import (
    DingTalkAuthStateRepository,
    DingTalkUserAuthorizationRepository,
)


class FakeTokenResult:
    access_token = "user-access-1"
    refresh_token = "user-refresh-1"
    expire_in = 7200
    refresh_expire_in = 2592000
    corp_id = "corp-1"


class FakeUserTokenClient:
    def __init__(self):
        self.auth_codes = []

    def exchange_auth_code(self, auth_code):
        self.auth_codes.append(auth_code)
        return FakeTokenResult()


class FailingUserTokenClient:
    def exchange_auth_code(self, auth_code):
        raise DingTalkApiError(
            code="DINGTALK_API_BUSINESS_ERROR",
            message="invalid auth code",
            details={"code": "InvalidAuthCode", "request_id": "req-token-failed"},
        )


class FakeCurrentUser:
    union_id = "union-target-1"
    open_id = "open-target-1"
    nick = "目标用户"


class FakeTargetUser:
    user_id = "example_approver_userid_a"
    union_id = "union-target-1"
    name = "目标用户"


class FakeContactClient:
    def __init__(self, *, current_union_id="union-target-1", target_union_id="union-target-1"):
        self.current_union_id = current_union_id
        self.target_union_id = target_union_id
        self.current_tokens = []
        self.target_user_ids = []

    def get_current_user(self, access_token):
        self.current_tokens.append(access_token)
        user = FakeCurrentUser()
        user.union_id = self.current_union_id
        return user

    def get_user_by_user_id(self, user_id):
        self.target_user_ids.append(user_id)
        user = FakeTargetUser()
        user.user_id = user_id
        user.union_id = self.target_union_id
        return user


def _configure_env(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'bot.db'}")
    monkeypatch.setenv("WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://bot.example.com")
    monkeypatch.setenv("DINGTALK_APP_KEY", "client-id")
    monkeypatch.setenv("DINGTALK_APP_SECRET", "client-secret")
    monkeypatch.setenv("DINGTALK_CORP_ID", "corp-1")
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("INSTALLER_BUILD_GIT_PULL_ENABLED", "false")
    reset_settings_cache()


def _engine_for_current_settings():
    settings = get_settings()
    init_database(settings)
    return get_engine(settings.database_url)


def _extract_state_from_html(html: str) -> str:
    return html.split('name="state" value="')[1].split('"')[0]


def test_todo_auth_page_rejects_unconfigured_target_user(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)

    with TestClient(create_app()) as client:
        response = client.get("/dingtalk/auth/todo/not-allowed")

    assert response.status_code == 404
    assert response.json()["detail"] == "target user not allowed"


def test_todo_auth_page_returns_open_auth_html_and_persists_state(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)

    with TestClient(create_app()) as client:
        response = client.get("/dingtalk/auth/todo/example_approver_userid_a")

    assert response.status_code == 200
    assert "import { openAuth } from" not in response.text
    assert "const sdkUrl =" in response.text
    assert "openAuthModulePromise = openAuthModulePromise || import(sdkUrl)" in response.text
    assert "openAuth(authRequest)" in response.text
    assert "钉钉授权组件加载失败" in response.text
    assert "dingtalk-design-libs@0.2.0/biz/openAuth/+esm" in response.text
    assert 'fetch("/dingtalk/auth/todo/exchange"' in response.text
    assert "notInDingTalk" in response.text
    assert "请在钉钉客户端内打开本页面后再授权" in response.text
    assert "当前浏览器不支持钉钉 openAuth" in response.text
    assert '"target_user_id": targetUserId' in response.text
    assert '"auth_code": authCode' in response.text
    assert "client-id" in response.text
    assert "corp-1" in response.text
    assert "Todo.Todo.Write,Contact.User.Read" in response.text
    assert "example_approver_userid_a" in response.text

    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        state = DingTalkAuthStateRepository(session).get_state(
            _extract_state_from_html(response.text)
        )
        assert state is not None
        assert state.target_user_id == "example_approver_userid_a"
        assert state.status == "PENDING"


def test_todo_auth_exchange_rejects_missing_state(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)

    with TestClient(create_app()) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_a",
                "state": "missing-state",
                "auth_code": "auth-code-1",
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "invalid auth state"


def test_todo_auth_exchange_rejects_expired_state(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)
    app = create_app()
    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        DingTalkAuthStateRepository(session).create_state(
            state="expired-state",
            target_user_id="example_approver_userid_a",
            scopes="Todo.Todo.Write",
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
        )

    with TestClient(app) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_a",
                "state": "expired-state",
                "auth_code": "auth-code-1",
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "auth state expired"
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        state = DingTalkAuthStateRepository(session).get_state("expired-state")
        assert state.status == "EXPIRED"
        assert state.error_message == "auth state expired"


def test_todo_auth_exchange_rejects_used_state(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)
    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        repository = DingTalkAuthStateRepository(session)
        repository.create_state(
            state="used-state",
            target_user_id="example_approver_userid_a",
            scopes="Todo.Todo.Write",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
        repository.mark_used("used-state", used_at=datetime.now(timezone.utc))

    with TestClient(create_app()) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_a",
                "state": "used-state",
                "auth_code": "auth-code-1",
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "invalid auth state"


def test_todo_auth_exchange_marks_target_mismatch_failed(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)
    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        DingTalkAuthStateRepository(session).create_state(
            state="target-mismatch-state",
            target_user_id="example_approver_userid_a",
            scopes="Todo.Todo.Write",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )

    with TestClient(create_app()) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_b",
                "state": "target-mismatch-state",
                "auth_code": "auth-code-1",
            },
        )

    assert response.status_code == 400
    assert response.json()["detail"] == "auth state target mismatch"
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        state = DingTalkAuthStateRepository(session).get_state("target-mismatch-state")
        assert state.status == "FAILED"
        assert state.error_message == "auth state target mismatch"


def test_todo_auth_exchange_marks_api_failure_failed(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)
    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        DingTalkAuthStateRepository(session).create_state(
            state="api-failure-state",
            target_user_id="example_approver_userid_a",
            scopes="Todo.Todo.Write",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
    monkeypatch.setattr(
        "app.api.routes_dingtalk_auth.build_user_token_client",
        lambda _settings: FailingUserTokenClient(),
    )

    with TestClient(create_app()) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_a",
                "state": "api-failure-state",
                "auth_code": "bad-auth-code",
            },
        )

    assert response.status_code == 502
    assert response.json()["detail"] == "dingtalk authorization exchange failed"
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        state = DingTalkAuthStateRepository(session).get_state("api-failure-state")
        assert state.status == "FAILED"
        assert state.error_message == "dingtalk api failed: DINGTALK_API_BUSINESS_ERROR"


def test_todo_auth_exchange_refuses_union_mismatch(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)
    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        DingTalkAuthStateRepository(session).create_state(
            state="state-1",
            target_user_id="example_approver_userid_a",
            scopes="Todo.Todo.Write",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
    monkeypatch.setattr(
        "app.api.routes_dingtalk_auth.build_user_token_client",
        lambda _settings: FakeUserTokenClient(),
    )
    monkeypatch.setattr(
        "app.api.routes_dingtalk_auth.build_contact_client",
        lambda _settings: FakeContactClient(
            current_union_id="union-current", target_union_id="union-target"
        ),
    )

    with TestClient(create_app()) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_a",
                "state": "state-1",
                "auth_code": "auth-code-1",
            },
        )

    assert response.status_code == 403
    assert response.json()["detail"] == "authorized user does not match target user"
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        assert DingTalkAuthStateRepository(session).get_state("state-1").status == "FAILED"
        assert (
            DingTalkUserAuthorizationRepository(session).get_by_user_id("example_approver_userid_a")
            is None
        )


def test_todo_auth_exchange_saves_authorization_and_marks_state_used(monkeypatch, tmp_path):
    _configure_env(monkeypatch, tmp_path)
    engine = _engine_for_current_settings()
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        DingTalkAuthStateRepository(session).create_state(
            state="state-1",
            target_user_id="example_approver_userid_a",
            scopes="Todo.Todo.Write,Contact.User.Read",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )
    token_client = FakeUserTokenClient()
    contact_client = FakeContactClient()
    monkeypatch.setattr(
        "app.api.routes_dingtalk_auth.build_user_token_client",
        lambda _settings: token_client,
    )
    monkeypatch.setattr(
        "app.api.routes_dingtalk_auth.build_contact_client",
        lambda _settings: contact_client,
    )

    with TestClient(create_app()) as client:
        response = client.post(
            "/dingtalk/auth/todo/exchange",
            json={
                "target_user_id": "example_approver_userid_a",
                "state": "state-1",
                "auth_code": "auth-code-1",
            },
        )

    assert response.status_code == 200
    assert "授权成功" in response.text
    assert token_client.auth_codes == ["auth-code-1"]
    assert contact_client.current_tokens == ["user-access-1"]
    assert contact_client.target_user_ids == ["example_approver_userid_a"]
    with DingTalkAuthStateRepository.session_scope(engine) as session:
        state = DingTalkAuthStateRepository(session).get_state("state-1")
        authorization = DingTalkUserAuthorizationRepository(session).get_by_user_id(
            "example_approver_userid_a"
        )
        assert state.status == "USED"
        assert authorization.union_id == "union-target-1"
        assert authorization.access_token_encrypted_or_raw_dev == "user-access-1"
        assert authorization.refresh_token_encrypted_or_raw_dev == "user-refresh-1"
