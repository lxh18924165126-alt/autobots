import httpx
import pytest

from app.dingtalk.errors import DingTalkError
from app.dingtalk.token import DingTalkAccessTokenClient


def test_access_token_client_caches_token_until_refresh_skew():
    calls = 0
    now = 1_000.0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.url == "https://api.dingtalk.com/v1.0/oauth2/accessToken"
        assert request.headers["Content-Type"] == "application/json"
        assert request.read() == b'{"appKey":"app-key","appSecret":"app-secret"}'
        return httpx.Response(200, json={"accessToken": "token-1", "expireIn": 7200})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    token_client = DingTalkAccessTokenClient(
        app_key="app-key",
        app_secret="app-secret",
        http_client=http_client,
        now=lambda: now,
    )

    assert token_client.get_access_token() == "token-1"
    assert token_client.get_access_token() == "token-1"
    assert calls == 1


def test_access_token_client_refreshes_before_expiry():
    calls = 0
    current_time = 1_000.0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"accessToken": f"token-{calls}", "expireIn": 600})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    token_client = DingTalkAccessTokenClient(
        app_key="app-key",
        app_secret="app-secret",
        refresh_skew_seconds=300,
        http_client=http_client,
        now=lambda: current_time,
    )

    assert token_client.get_access_token() == "token-1"
    current_time = 1_301.0
    assert token_client.get_access_token() == "token-2"
    assert calls == 2


def test_access_token_client_raises_for_http_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": "failed"})

    token_client = DingTalkAccessTokenClient(
        app_key="app-key",
        app_secret="app-secret",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    with pytest.raises(DingTalkError) as exc_info:
        token_client.get_access_token()

    assert exc_info.value.code == "DINGTALK_TOKEN_HTTP_ERROR"
