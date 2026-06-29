import json

import httpx
import pytest

from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.sender import DingTalkSender


def test_session_webhook_text_payload():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"success": True})

    sender = DingTalkSender(http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    sender.send_by_session_webhook(
        "https://example.invalid/session",
        message_type="text",
        content="hello",
        at_user_ids=["user-1"],
    )

    assert requests == [
        {
            "msgtype": "text",
            "text": {"content": "hello"},
            "at": {"atUserIds": ["user-1"], "isAtAll": False},
        }
    ]


def test_session_webhook_markdown_payload():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return httpx.Response(200, json={"success": True})

    sender = DingTalkSender(http_client=httpx.Client(transport=httpx.MockTransport(handler)))

    sender.send_by_session_webhook(
        "https://example.invalid/session",
        message_type="markdown",
        title="状态",
        content="## ok",
    )

    assert requests[0]["msgtype"] == "markdown"
    assert requests[0]["markdown"] == {"title": "状态", "text": "## ok"}


def test_private_message_msg_param_is_json_string():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True})

    sender = DingTalkSender(
        robot_code="robot-code",
        access_token_getter=lambda: "token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    sender.send_private_message("user-1", message_type="text", content="hello")

    assert captured["url"] == "https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend"
    assert captured["headers"]["x-acs-dingtalk-access-token"] == "token-1"
    assert captured["body"]["robotCode"] == "robot-code"
    assert captured["body"]["userIds"] == ["user-1"]
    assert captured["body"]["msgKey"] == "sampleText"
    assert json.loads(captured["body"]["msgParam"]) == {"content": "hello"}


def test_file_payload_uses_sample_file_msg_key():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"ok": True})

    sender = DingTalkSender(
        robot_code="robot-code",
        access_token_getter=lambda: "token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    sender.send_group_message(
        "open-cid",
        message_type="file",
        media_id="media-1",
        file_name="report.pdf",
        file_type="pdf",
    )

    assert captured["body"]["msgKey"] == "sampleFile"
    assert json.loads(captured["body"]["msgParam"]) == {
        "mediaId": "media-1",
        "fileName": "report.pdf",
        "fileType": "pdf",
    }


def test_sender_raises_for_dingtalk_business_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"code": "invalidOpenConversationId", "message": "invalid id"},
        )

    sender = DingTalkSender(
        robot_code="robot-code",
        access_token_getter=lambda: "token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        sender.send_group_message("bad-open-cid", message_type="text", content="hello")

    assert exc_info.value.code == "DINGTALK_API_BUSINESS_ERROR"
    assert exc_info.value.details["code"] == "invalidOpenConversationId"
