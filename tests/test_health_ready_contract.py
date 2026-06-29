from fastapi.testclient import TestClient

from app.main import app


def test_health_matches_m2_contract():
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "service": "dingtalk-local-llm-agent-bot",
        "version": "0.1.0",
        "port": 16498,
        "agent_framework": "langgraph",
    }


def test_ready_does_not_expose_secret_values():
    client = TestClient(app)

    response = client.get("/ready")

    assert response.status_code == 200
    payload = response.json()
    rendered = str(payload).lower()
    assert "app_secret" not in rendered
    assert "access_token" not in rendered
    assert payload["langgraph"]["framework"] == "langgraph"
