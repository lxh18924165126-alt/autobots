from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.main import app


class FakeOrchestrator:
    def invoke(self, message):
        return {"status": "not_implemented", "milestone": "M5", "msg_id": message.msg_id}


def _configure_debug(monkeypatch, *, enabled: bool = True) -> None:
    monkeypatch.setenv("DEBUG_TOKEN", "test-debug-token")
    monkeypatch.setenv("SECURITY_ALLOW_DEBUG_ROUTES", "true" if enabled else "false")
    reset_settings_cache()


def test_debug_plan_requires_debug_token(monkeypatch):
    _configure_debug(monkeypatch)
    client = TestClient(app)

    response = client.post("/debug/plan", json={"message": "查一下系统状态"})

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid debug token"


def test_debug_routes_can_be_disabled(monkeypatch):
    _configure_debug(monkeypatch, enabled=False)
    client = TestClient(app)

    response = client.post(
        "/debug/plan",
        headers={"X-Debug-Token": "test-debug-token"},
        json={"message": "查一下系统状态"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "debug routes disabled"


def test_debug_plan_returns_safe_placeholder(monkeypatch):
    _configure_debug(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/debug/plan",
        headers={"X-Debug-Token": "test-debug-token"},
        json={
            "message": "查一下系统状态",
            "sender_staff_id": "user-1",
            "conversation_id": "cid-1",
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "status": "not_implemented",
        "milestone": "M3",
        "executes_tool": False,
    }


def test_debug_langgraph_constructs_message_and_calls_orchestrator_stub(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'debug.db'}")
    monkeypatch.setattr("app.api.routes_debug.AgentOrchestrator", FakeOrchestrator)
    _configure_debug(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/debug/langgraph",
        headers={"X-Debug-Token": "test-debug-token"},
        json={
            "message": "查一下系统状态",
            "sender_staff_id": "user-1",
            "conversation_id": "cid-1",
            "conversation_type": "2",
            "is_in_at_list": True,
        },
    )

    assert response.status_code == 200
    assert response.json()["workflow"]["status"] == "not_implemented"
    assert response.json()["message"]["msgId"] == "debug-user-1-cid-1"


def test_debug_run_tool_is_policy_guard_placeholder(monkeypatch):
    _configure_debug(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/debug/run-tool",
        headers={"X-Debug-Token": "test-debug-token"},
        json={"tool_name": "system_status", "tool_args": {}},
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "status": "not_implemented",
        "milestone": "M4",
        "policy_guard_required": True,
    }
