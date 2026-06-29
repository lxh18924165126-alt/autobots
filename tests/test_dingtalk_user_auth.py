import json

import httpx
import pytest

from app.dingtalk.contact import DingTalkContactClient
from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.user_auth import DingTalkUserAccessTokenClient


def test_user_access_token_client_exchanges_auth_code():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = request.content
        return httpx.Response(
            200,
            json={
                "accessToken": "user-access-1",
                "refreshToken": "user-refresh-1",
                "expireIn": 7200,
                "refreshExpireIn": 2592000,
                "corpId": "corp-1",
            },
        )

    client = DingTalkUserAccessTokenClient(
        client_id="client-id",
        client_secret="client-secret",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = client.exchange_auth_code("auth-code-1")

    assert captured["url"] == "https://api.dingtalk.com/v1.0/oauth2/userAccessToken"
    assert b'"grantType":"authorization_code"' in captured["json"]
    assert b'"code":"auth-code-1"' in captured["json"]
    assert result.access_token == "user-access-1"
    assert result.refresh_token == "user-refresh-1"
    assert result.expire_in == 7200
    assert result.refresh_expire_in == 2592000
    assert result.corp_id == "corp-1"


def test_user_access_token_client_refreshes_token():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["json"] = request.content
        return httpx.Response(
            200,
            json={
                "accessToken": "user-access-2",
                "refreshToken": "user-refresh-2",
                "expireIn": 7200,
            },
        )

    client = DingTalkUserAccessTokenClient(
        client_id="client-id",
        client_secret="client-secret",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = client.refresh_user_token("user-refresh-1")

    assert b'"grantType":"refresh_token"' in captured["json"]
    assert b'"refreshToken":"user-refresh-1"' in captured["json"]
    assert result.access_token == "user-access-2"
    assert result.refresh_token == "user-refresh-2"


def test_user_access_token_client_raises_for_business_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"code": "Forbidden", "message": "scope missing", "requestId": "req-1"},
        )

    client = DingTalkUserAccessTokenClient(
        client_id="client-id",
        client_secret="client-secret",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        client.exchange_auth_code("auth-code-1")

    assert exc_info.value.code == "DINGTALK_API_BUSINESS_ERROR"
    assert exc_info.value.details["request_id"] == "req-1"


def test_contact_client_gets_current_user_with_user_token():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        return httpx.Response(
            200,
            json={"unionId": "union-1", "openId": "open-1", "nick": "测试用户"},
        )

    client = DingTalkContactClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    result = client.get_current_user("user-access-1")

    assert captured["url"] == "https://api.dingtalk.com/v1.0/contact/users/me"
    assert captured["headers"]["x-acs-dingtalk-access-token"] == "user-access-1"
    assert result.union_id == "union-1"
    assert result.open_id == "open-1"


def test_contact_client_gets_enterprise_user_by_user_id():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = request.content
        return httpx.Response(
            200,
            json={
                "errcode": 0,
                "result": {
                    "userid": "user-1",
                    "unionid": "union-1",
                    "name": "测试用户",
                },
            },
        )

    client = DingTalkContactClient(
        enterprise_access_token_getter=lambda: "enterprise-token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = client.get_user_by_user_id("user-1")

    assert captured["url"] == (
        "https://oapi.dingtalk.com/topapi/v2/user/get?"
        "access_token=enterprise-token-1"
    )
    assert b'"userid":"user-1"' in captured["json"]
    assert result.user_id == "user-1"
    assert result.union_id == "union-1"


def test_contact_client_lists_all_enterprise_users_across_departments():
    requests: list[tuple[str, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append((str(request.url), request.content))
        body = json.loads(request.content)
        if request.url.path == "/topapi/v2/department/listsub":
            if body["dept_id"] == 1:
                return httpx.Response(
                    200,
                    json={
                        "errcode": 0,
                        "result": [
                            {"dept_id": 10, "name": "研发部"},
                            {"dept_id": 20, "name": "实施部"},
                        ],
                    },
                )
            return httpx.Response(200, json={"errcode": 0, "result": []})
        if request.url.path == "/topapi/user/listsimple":
            if body["dept_id"] == 1 and body["cursor"] == 0:
                return httpx.Response(
                    200,
                    json={
                        "errcode": 0,
                        "result": {
                            "has_more": True,
                            "next_cursor": 100,
                            "list": [{"userid": "user-root", "name": "总部用户"}],
                        },
                    },
                )
            if body["cursor"] == 100:
                return httpx.Response(
                    200,
                    json={
                        "errcode": 0,
                        "result": {
                            "has_more": False,
                            "list": [{"userid": "user-page-2", "name": "第二页用户"}],
                        },
                    },
                )
            if body["dept_id"] == 10:
                return httpx.Response(
                    200,
                    json={
                        "errcode": 0,
                        "result": {
                            "has_more": False,
                            "list": [
                                {"userid": "user-rd", "name": "研发用户"},
                                {"userid": "user-root", "name": "重复用户"},
                            ],
                        },
                    },
                )
            return httpx.Response(
                200,
                json={
                    "errcode": 0,
                    "result": {
                        "has_more": False,
                        "list": [{"userid": "user-impl", "name": "实施用户"}],
                    },
                },
            )
        raise AssertionError(f"unexpected URL: {request.url}")

    client = DingTalkContactClient(
        enterprise_access_token_getter=lambda: "enterprise-token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    users = client.list_enterprise_users()

    assert [(user.name, user.user_id) for user in users] == [
        ("总部用户", "user-root"),
        ("第二页用户", "user-page-2"),
        ("研发用户", "user-rd"),
        ("实施用户", "user-impl"),
    ]
    assert all("access_token=enterprise-token-1" in url for url, _body in requests)


def test_contact_client_raises_for_enterprise_business_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"errcode": 88, "errmsg": "missing scope"})

    client = DingTalkContactClient(
        enterprise_access_token_getter=lambda: "enterprise-token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        client.get_user_by_user_id("user-1")

    assert exc_info.value.code == "DINGTALK_API_BUSINESS_ERROR"
    assert exc_info.value.details["errcode"] == 88
