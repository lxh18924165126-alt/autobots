from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.main import create_app


def test_work_todo_detail_page_returns_html(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'bot.db'}")
    monkeypatch.setenv("WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("INSTALLER_BUILD_GIT_PULL_ENABLED", "false")
    reset_settings_cache()

    with TestClient(create_app()) as client:
        response = client.get("/dingtalk/todo/work-detail/source-1")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "工作待办详情" in response.text
    assert "source-1" in response.text


def test_work_todo_detail_page_is_available_under_auth_prefix(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'bot.db'}")
    monkeypatch.setenv("WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("INSTALLER_BUILD_GIT_PULL_ENABLED", "false")
    reset_settings_cache()

    with TestClient(create_app()) as client:
        response = client.get("/dingtalk/auth/work-detail/source-1")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "工作待办详情" in response.text
    assert "source-1" in response.text
