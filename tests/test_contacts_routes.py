import httpx
from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.main import create_app


def _configure_contacts_api(monkeypatch, *, enabled: bool = True) -> None:
    monkeypatch.setenv("CONTACTS_API_ENABLED", "true" if enabled else "false")
    monkeypatch.setenv("CONTACTS_API_TOKEN", "contacts-token-1")
    monkeypatch.setenv("DINGTALK_APP_KEY", "app-key")
    monkeypatch.setenv("DINGTALK_APP_SECRET", "app-secret")
    monkeypatch.setenv("INSTALLER_BUILD_SCHEDULER_ENABLED", "false")
    reset_settings_cache()


def test_contacts_users_route_can_be_disabled(monkeypatch):
    _configure_contacts_api(monkeypatch, enabled=False)

    with TestClient(create_app()) as client:
        response = client.get(
            "/contacts/users",
            headers={"Authorization": "Bearer contacts-token-1"},
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "contacts api disabled"


def test_contacts_users_route_requires_bearer_token(monkeypatch):
    _configure_contacts_api(monkeypatch)

    with TestClient(create_app()) as client:
        response = client.get("/contacts/users")

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid contacts token"


def test_contacts_users_route_returns_name_and_user_id_only(monkeypatch):
    _configure_contacts_api(monkeypatch)
    real_httpx_client = httpx.Client

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url == "https://api.dingtalk.com/v1.0/oauth2/accessToken":
            return httpx.Response(
                200,
                json={"accessToken": "enterprise-token-1", "expireIn": 7200},
            )
        if request.url.path == "/topapi/v2/department/listsub":
            return httpx.Response(200, json={"errcode": 0, "result": []})
        if request.url.path == "/topapi/user/listsimple":
            return httpx.Response(
                200,
                json={
                    "errcode": 0,
                    "result": {
                        "has_more": False,
                        "list": [{"userid": "user-1", "name": "测试用户"}],
                    },
                },
            )
        raise AssertionError(f"unexpected URL: {request.url}")

    monkeypatch.setattr(
        "app.api.routes_contacts.httpx.Client",
        lambda timeout=30: real_httpx_client(
            transport=httpx.MockTransport(handler),
            timeout=timeout,
        ),
    )

    with TestClient(create_app()) as client:
        response = client.get(
            "/contacts/users",
            headers={"Authorization": "Bearer contacts-token-1"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "total": 1,
        "users": [{"name": "测试用户", "userId": "user-1"}],
    }


def test_contacts_users_route_reuses_enterprise_access_token(monkeypatch):
    _configure_contacts_api(monkeypatch)
    real_httpx_client = httpx.Client
    token_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal token_calls
        if request.url == "https://api.dingtalk.com/v1.0/oauth2/accessToken":
            token_calls += 1
            return httpx.Response(
                200,
                json={"accessToken": "enterprise-token-1", "expireIn": 7200},
            )
        if request.url.path == "/topapi/v2/department/listsub":
            return httpx.Response(200, json={"errcode": 0, "result": []})
        if request.url.path == "/topapi/user/listsimple":
            return httpx.Response(
                200,
                json={
                    "errcode": 0,
                    "result": {
                        "has_more": False,
                        "list": [{"userid": "user-1", "name": "测试用户"}],
                    },
                },
            )
        raise AssertionError(f"unexpected URL: {request.url}")

    monkeypatch.setattr(
        "app.api.routes_contacts.httpx.Client",
        lambda timeout=30: real_httpx_client(
            transport=httpx.MockTransport(handler),
            timeout=timeout,
        ),
    )

    with TestClient(create_app()) as client:
        first_response = client.get(
            "/contacts/users",
            headers={"Authorization": "Bearer contacts-token-1"},
        )
        second_response = client.get(
            "/contacts/users",
            headers={"Authorization": "Bearer contacts-token-1"},
        )

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert token_calls == 1
