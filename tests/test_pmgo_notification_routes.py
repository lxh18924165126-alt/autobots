from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.main import create_app


class RecordingActionExecutor:
    def __init__(self, *, fail_user_id: str | None = None) -> None:
        self.fail_user_id = fail_user_id
        self.calls = []

    def execute(self, actions, state):
        self.calls.append({"actions": actions, "state": state})
        action = actions[0]
        if action.target_user_id == self.fail_user_id:
            return [
                {
                    "ok": False,
                    "action": action.action,
                    "target_user_id": action.target_user_id,
                    "message": "private send failed",
                }
            ]
        return [
            {
                "ok": True,
                "action": action.action,
                "target_user_id": action.target_user_id,
                "content": action.content,
            }
        ]


def _configure(monkeypatch, *, dry_run: bool = False) -> None:
    monkeypatch.setenv("PMGO_NOTIFY_TOKEN", "notify-token-1")
    monkeypatch.setenv("DINGTALK_ACTION_DRY_RUN", "true" if dry_run else "false")
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    reset_settings_cache()


def _payload() -> dict:
    return {
        "recipients": ["user-1", "user-2"],
        "task_no": "PMGO-123",
        "title": "补充项目周报",
        "project_name": "研发效能平台",
        "creator_name": "张三",
        "task_url": "https://pmgo.example.com/tasks/PMGO-123",
    }


def _pmgo_payload() -> dict:
    return {
        "recipientDingtalkUserIds": ["user-1", "user-2"],
        "taskNo": "PMGO-123",
        "taskTitle": "补充项目周报",
        "projectName": "研发效能平台",
        "creatorName": "张三",
        "taskUrl": "https://pmgo.example.com/tasks/PMGO-123",
    }


def test_task_assignment_notification_requires_bearer_token(monkeypatch):
    _configure(monkeypatch)

    with TestClient(create_app()) as client:
        response = client.post("/pmgo/notifications/task-assignment", json=_payload())

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid pmgo notify token"


def test_task_assignment_notification_validates_payload(monkeypatch):
    _configure(monkeypatch)
    payload = _payload()
    payload["recipients"] = []

    with TestClient(create_app()) as client:
        response = client.post(
            "/pmgo/notifications/task-assignment",
            json=payload,
            headers={"Authorization": "Bearer notify-token-1"},
        )

    assert response.status_code == 422


def test_task_assignment_notification_dry_run_does_not_call_sender(monkeypatch):
    _configure(monkeypatch, dry_run=True)

    with TestClient(create_app()) as client:
        response = client.post(
            "/pmgo/notifications/task-assignment",
            json=_payload(),
            headers={"Authorization": "Bearer notify-token-1"},
        )

    body = response.json()
    assert response.status_code == 200
    assert body["dry_run"] is True
    assert body["total"] == 2
    assert body["succeeded"] == 2
    assert body["failed"] == 0
    assert [item["target_user_id"] for item in body["results"]] == ["user-1", "user-2"]
    assert all(item["dry_run"] is True for item in body["results"])


def test_task_assignment_notification_sends_private_markdown(monkeypatch):
    _configure(monkeypatch)
    app = create_app()
    executor = RecordingActionExecutor()
    app.state.pmgo_notify_action_executor = executor

    with TestClient(app) as client:
        response = client.post(
            "/pmgo/notifications/task-assignment",
            json=_payload(),
            headers={"Authorization": "Bearer notify-token-1"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["dry_run"] is False
    assert body["succeeded"] == 2
    assert body["failed"] == 0
    assert len(executor.calls) == 2
    first_action = executor.calls[0]["actions"][0]
    assert first_action.action == "PRIVATE_REPLY"
    assert first_action.message_type == "markdown"
    assert first_action.target_user_id == "user-1"
    assert "PMGO-123" in first_action.content
    assert "补充项目周报" in first_action.content
    assert "研发效能平台" in first_action.content
    assert "张三" in first_action.content
    assert "https://pmgo.example.com/tasks/PMGO-123" in first_action.content


def test_task_assignment_notification_accepts_pmgo_payload(monkeypatch):
    _configure(monkeypatch)
    app = create_app()
    executor = RecordingActionExecutor()
    app.state.pmgo_notify_action_executor = executor

    with TestClient(app) as client:
        response = client.post(
            "/pmgo/notifications/task-assignment",
            json=_pmgo_payload(),
            headers={"Authorization": "Bearer notify-token-1"},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["succeeded"] == 2
    assert len(executor.calls) == 2
    first_action = executor.calls[0]["actions"][0]
    assert first_action.target_user_id == "user-1"
    assert "PMGO-123" in first_action.content
    assert "补充项目周报" in first_action.content


def test_task_assignment_notification_keeps_sending_when_one_recipient_fails(
    monkeypatch,
):
    _configure(monkeypatch)
    app = create_app()
    app.state.pmgo_notify_action_executor = RecordingActionExecutor(fail_user_id="user-1")

    with TestClient(app) as client:
        response = client.post(
            "/pmgo/notifications/task-assignment",
            json=_payload(),
            headers={"Authorization": "Bearer notify-token-1"},
        )

    body = response.json()
    assert response.status_code == 200
    assert body["ok"] is False
    assert body["succeeded"] == 1
    assert body["failed"] == 1
    assert [item["target_user_id"] for item in body["results"]] == ["user-1", "user-2"]
    assert body["results"][0]["ok"] is False
    assert body["results"][1]["ok"] is True
