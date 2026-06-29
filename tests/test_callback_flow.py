import json

from fastapi.testclient import TestClient

from app.core.config import reset_settings_cache
from app.main import app
from app.storage.db import get_engine
from app.storage.repositories import MessageRepository, SessionRepository


class FakeOrchestrator:
    last_message = None

    def handle_confirmation_message(self, message):
        if message.text_content.startswith("确认 "):
            return {
                "status": "confirmed",
                "msg_id": message.msg_id,
                "text": message.text_content,
            }
        return None

    def invoke(self, message):
        FakeOrchestrator.last_message = message
        return {
            "status": "not_implemented",
            "milestone": "M5",
            "msg_id": message.msg_id,
            "message": message,
            "attachments": [item.model_dump(mode="json") for item in message.message_attachments],
        }


def _configure_test_app(monkeypatch, tmp_path) -> str:
    database_url = f"sqlite:///{tmp_path / 'callback.db'}"
    FakeOrchestrator.last_message = None
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("DINGTALK_VERIFY_CALLBACK_SIGNATURE", "false")
    monkeypatch.setattr("app.dingtalk.receiver.AgentOrchestrator", FakeOrchestrator)
    reset_settings_cache()
    get_engine.cache_clear()
    return database_url


def _payload(**overrides):
    payload = {
        "msgId": "msg-1",
        "conversationId": "cid-1",
        "conversationType": "2",
        "conversationTitle": "测试群",
        "senderStaffId": "user-1",
        "senderNick": "张三",
        "isInAtList": True,
        "sessionWebhook": "https://example.invalid/session-token",
        "sessionWebhookExpiredTime": 1710000000000,
        "msgtype": "text",
        "text": {"content": "@机器人 查一下系统状态"},
    }
    payload.update(overrides)
    return payload


def test_callback_saves_message_and_updates_session(monkeypatch, tmp_path):
    database_url = _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post("/dingtalk/callback", json=_payload())

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["workflow"]["status"] == "not_implemented"

    engine = get_engine(database_url)
    with MessageRepository.session_scope(engine) as session:
        message = MessageRepository(session).get_by_msg_id("msg-1")
        session_record = SessionRepository(session).get_session("cid-1", "user-1")

        assert message.text_content == "@机器人 查一下系统状态"
        assert session_record.session_webhook_redacted == "ht********en"
        assert session_record.session_webhook_encrypted_or_raw_dev.endswith("session-token")


def test_robot_root_reports_callback_path():
    client = TestClient(app)

    response = client.get("/robot")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "service": "dingtalk-local-llm-agent-bot",
        "receive_path": "/robot/chat",
    }


def test_robot_chat_reuses_dingtalk_callback_flow(monkeypatch, tmp_path):
    database_url = _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post("/robot/chat", json=_payload(msgId="robot-msg-1"))

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["workflow"]["msg_id"] == "robot-msg-1"

    engine = get_engine(database_url)
    with MessageRepository.session_scope(engine) as session:
        message = MessageRepository(session).get_by_msg_id("robot-msg-1")
        session_record = SessionRepository(session).get_session("cid-1", "user-1")

        assert message.conversation_title == "测试群"
        assert session_record.session_webhook_redacted == "ht********en"


def test_robot_chat_get_is_connectivity_probe():
    client = TestClient(app)

    response = client.get("/robot/chat")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "method": "GET",
        "receive_path": "/robot/chat",
        "post_required_for_messages": True,
    }


def test_chat_alias_supports_proxy_that_strips_robot_prefix(monkeypatch, tmp_path):
    database_url = _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post("/chat", json=_payload(msgId="stripped-prefix-msg-1"))

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["workflow"]["msg_id"] == "stripped-prefix-msg-1"

    engine = get_engine(database_url)
    with MessageRepository.session_scope(engine) as session:
        message = MessageRepository(session).get_by_msg_id("stripped-prefix-msg-1")

        assert message.sender_staff_id == "user-1"


def test_chat_alias_get_is_connectivity_probe_for_stripped_prefix():
    client = TestClient(app)

    response = client.get("/chat")

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "method": "GET",
        "receive_path": "/robot/chat",
        "post_required_for_messages": True,
    }


def test_callback_deduplicates_msg_id(monkeypatch, tmp_path):
    _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    first = client.post("/dingtalk/callback", json=_payload())
    second = client.post("/dingtalk/callback", json=_payload())

    assert first.json()["ok"] is True
    assert second.json() == {"ok": True, "duplicate": True, "msg_id": "msg-1"}


def test_group_message_without_at_is_saved_but_not_sent_to_workflow(monkeypatch, tmp_path):
    _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post(
        "/dingtalk/callback",
        json=_payload(msgId="msg-2", isInAtList=False, text={"content": "查一下系统状态"}),
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "ignored": True,
        "reason": "group_message_not_at_bot",
        "msg_id": "msg-2",
    }


def test_rich_text_group_message_without_at_is_saved_but_not_sent_to_workflow(
    monkeypatch,
    tmp_path,
):
    _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post(
        "/dingtalk/callback",
        json=_payload(
            msgId="msg-rich-not-at",
            isInAtList=False,
            msgtype="richText",
            text=None,
            content={
                "richText": [
                    {"text": "请创建任务：截图按钮错位"},
                    {"type": "picture", "downloadCode": "download-code-1"},
                ]
            },
        ),
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "ignored": True,
        "reason": "group_message_not_at_bot",
        "msg_id": "msg-rich-not-at",
    }
    assert FakeOrchestrator.last_message is None


def test_empty_text_message_returns_instruction_hint(monkeypatch, tmp_path):
    _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post(
        "/dingtalk/callback",
        json=_payload(msgId="msg-3", text={"content": "   "}),
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "needs_instruction": True,
        "message": "请提供指令内容",
        "msg_id": "msg-3",
    }


def test_rich_text_with_text_is_saved_and_sent_to_workflow(monkeypatch, tmp_path):
    database_url = _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post(
        "/dingtalk/callback",
        json=_payload(
            msgId="msg-rich-1",
            msgtype="richText",
            text=None,
            content={
                "richText": [
                    {"type": "text", "text": "@机器人 请创建需求：截图按钮错位"},
                    {"type": "picture", "downloadCode": "download-code-1"},
                ]
            },
        ),
    )

    assert response.status_code == 200
    assert response.json()["workflow"]["msg_id"] == "msg-rich-1"
    assert "download-code-1" not in json.dumps(response.json(), ensure_ascii=False)
    assert FakeOrchestrator.last_message is not None
    assert FakeOrchestrator.last_message.text_content == "@机器人 请创建需求：截图按钮错位"
    assert len(FakeOrchestrator.last_message.message_attachments) == 1

    engine = get_engine(database_url)
    with MessageRepository.session_scope(engine) as session:
        message = MessageRepository(session).get_by_msg_id("msg-rich-1")
        assert message.text_content == "@机器人 请创建需求：截图按钮错位"
        assert "download-code-1" not in json.dumps(message.raw_payload_json, ensure_ascii=False)
        assert message.raw_payload_json["content"]["richText"][1]["downloadCode"] == "***"


def test_rich_text_picture_only_returns_instruction_hint(monkeypatch, tmp_path):
    _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post(
        "/dingtalk/callback",
        json=_payload(
            msgId="msg-rich-picture-only",
            msgtype="richText",
            text=None,
            content={"richText": [{"type": "picture", "downloadCode": "download-code-1"}]},
        ),
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "needs_instruction": True,
        "message": "请补充图片对应的文字指令",
        "msg_id": "msg-rich-picture-only",
    }
    assert FakeOrchestrator.last_message is None


def test_confirmation_message_uses_confirmation_handler(monkeypatch, tmp_path):
    _configure_test_app(monkeypatch, tmp_path)
    client = TestClient(app)

    response = client.post(
        "/dingtalk/callback",
        json=_payload(msgId="msg-4", text={"content": "确认 task-123"}),
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "msg_id": "msg-4",
        "workflow": {
            "status": "confirmed",
            "msg_id": "msg-4",
            "text": "确认 task-123",
        },
    }
