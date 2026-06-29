import json
from pathlib import Path

import httpx
import pytest

from app.core.config import Settings
from app.dingtalk import actions as dingtalk_actions
from app.dingtalk.actions import DingTalkActionExecutor
from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.media import DingTalkMediaClient
from app.dingtalk.message_files import DingTalkMessageFileDownloader
from app.tools.schemas import ActionDirective


class RecordingSender:
    def __init__(self) -> None:
        self.calls = []

    def send_by_session_webhook(self, session_webhook, **kwargs):
        self.calls.append(("session", session_webhook, kwargs))
        return {"ok": True}

    def send_private_message(self, user_id, **kwargs):
        self.calls.append(("private", user_id, kwargs))
        return {"ok": True}

    def send_group_message(self, open_conversation_id, **kwargs):
        self.calls.append(("group", open_conversation_id, kwargs))
        return {"ok": True}


class FailingFirstPrivateSender(RecordingSender):
    def send_private_message(self, user_id, **kwargs):
        self.calls.append(("private", user_id, kwargs))
        if user_id == "admin-1":
            raise DingTalkApiError(
                code="DINGTALK_PRIVATE_SEND_FAILED",
                message="private send failed",
            )
        return {"ok": True}


class RecordingMedia:
    def upload_media(self, file_path):
        return "media-1"


def test_action_executor_dry_run_does_not_call_sender(tmp_path):
    sender = RecordingSender()
    executor = DingTalkActionExecutor(sender=sender, dry_run=True)

    result = executor.execute(
        [ActionDirective(action="SESSION_REPLY", message_type="text", content="hello")],
        {"thread_id": "cid:user", "message": None},
    )

    assert sender.calls == []
    assert result[0]["dry_run"] is True
    assert result[0]["action"] == "SESSION_REPLY"


def test_action_executor_sends_session_and_private_messages(tmp_path):
    sender = RecordingSender()
    executor = DingTalkActionExecutor(sender=sender, dry_run=False)

    executor.execute(
        [
            ActionDirective(action="SESSION_REPLY", message_type="text", content="hello"),
            ActionDirective(
                action="PRIVATE_REPLY",
                message_type="markdown",
                target_user_id="user-1",
                title="状态",
                content="## ok",
            ),
        ],
        {"session_webhook": "https://example.invalid/session", "thread_id": "cid:user"},
    )

    assert sender.calls[0] == (
        "session",
        "https://example.invalid/session",
        {"message_type": "text", "content": "hello", "title": None, "at_user_ids": []},
    )
    assert sender.calls[1] == (
        "private",
        "user-1",
        {"message_type": "markdown", "content": "## ok", "title": "状态"},
    )


def test_action_executor_passes_group_at_user_ids(tmp_path):
    sender = RecordingSender()
    executor = DingTalkActionExecutor(sender=sender, dry_run=False)

    executor.execute(
        [
            ActionDirective(
                action="GROUP_PUSH",
                message_type="text",
                target_conversation_id="open-cid-1",
                content="审批已通过",
                at_user_ids=["applicant-1"],
            )
        ],
        {"thread_id": "cid:user"},
    )

    assert sender.calls == [
        (
            "group",
            "open-cid-1",
            {
                "message_type": "text",
                "content": "审批已通过",
                "title": None,
                "at_user_ids": ["applicant-1"],
            },
        )
    ]


def test_action_executor_keeps_sending_when_one_action_fails(tmp_path):
    sender = FailingFirstPrivateSender()
    executor = DingTalkActionExecutor(sender=sender, dry_run=False)

    result = executor.execute(
        [
            ActionDirective(
                action="PRIVATE_REPLY",
                message_type="markdown",
                target_user_id="admin-1",
                content="通知 1",
            ),
            ActionDirective(
                action="PRIVATE_REPLY",
                message_type="markdown",
                target_user_id="admin-2",
                content="通知 2",
            ),
        ],
        {"thread_id": "cid:user"},
    )

    assert result[0]["ok"] is False
    assert result[0]["action"] == "PRIVATE_REPLY"
    assert result[1] == {"ok": True}
    assert [call[1] for call in sender.calls] == ["admin-1", "admin-2"]


def test_action_executor_marks_missing_session_webhook_as_failure_when_live(tmp_path):
    sender = RecordingSender()
    executor = DingTalkActionExecutor(sender=sender, dry_run=False)

    result = executor.execute(
        [ActionDirective(action="SESSION_REPLY", message_type="text", content="hello")],
        {"thread_id": "cid:user"},
    )

    assert sender.calls == []
    assert result[0]["ok"] is False
    assert result[0]["action"] == "SESSION_REPLY"
    assert "session webhook" in result[0]["message"]


def test_build_action_executor_wires_live_sender_from_settings(tmp_path):
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path),
        dingtalk_action_dry_run=False,
        dingtalk_app_key="app-key",
        dingtalk_app_secret="app-secret",
        dingtalk_robot_code="robot-code",
    )

    executor = dingtalk_actions.build_dingtalk_action_executor(settings)

    assert executor.dry_run is False
    assert executor.settings is settings
    assert executor.sender.robot_code == "robot-code"
    assert executor.sender.access_token_getter is not None
    assert executor.media_client is not None


def test_action_executor_uploads_file_before_private_file_message(tmp_path):
    report = tmp_path / "report.pdf"
    report.write_text("pdf", encoding="utf-8")
    sender = RecordingSender()
    executor = DingTalkActionExecutor(
        sender=sender,
        media_client=RecordingMedia(),
        settings=Settings(_env_file=None, workspace_dir=str(tmp_path)),
        dry_run=False,
    )

    executor.execute(
        [
            ActionDirective(
                action="SEND_FILE_TO_USER",
                message_type="file",
                target_user_id="user-1",
                file_path=str(report),
                file_name="report.pdf",
                file_type="pdf",
            )
        ],
        {"thread_id": "cid:user"},
    )

    assert sender.calls[0] == (
        "private",
        "user-1",
        {
            "message_type": "file",
            "media_id": "media-1",
            "file_name": "report.pdf",
            "file_type": "pdf",
        },
    )


def test_action_executor_uploads_png_before_group_file_message(tmp_path):
    image = tmp_path / "demo.png"
    image.write_bytes(b"png")
    sender = RecordingSender()
    executor = DingTalkActionExecutor(
        sender=sender,
        media_client=RecordingMedia(),
        settings=Settings(_env_file=None, workspace_dir=str(tmp_path)),
        dry_run=False,
    )

    executor.execute(
        [
            ActionDirective(
                action="SEND_FILE_TO_GROUP",
                message_type="file",
                target_conversation_id="open-cid",
                file_path=str(image),
                file_name="demo.png",
                file_type="png",
            )
        ],
        {"thread_id": "cid:user"},
    )

    assert sender.calls[0] == (
        "group",
        "open-cid",
        {
            "message_type": "file",
            "media_id": "media-1",
            "file_name": "demo.png",
            "file_type": "png",
        },
    )


def test_action_executor_rejects_file_outside_workspace(tmp_path):
    outside = Path.cwd() / "outside.pdf"
    executor = DingTalkActionExecutor(
        sender=RecordingSender(),
        media_client=RecordingMedia(),
        settings=Settings(_env_file=None, workspace_dir=str(tmp_path)),
        dry_run=False,
    )

    result = executor.execute(
        [
            ActionDirective(
                action="SEND_FILE_TO_USER",
                message_type="file",
                target_user_id="user-1",
                file_path=str(outside),
                file_name="outside.pdf",
                file_type="pdf",
            )
        ],
        {"thread_id": "cid:user"},
    )

    assert result[0]["ok"] is False
    assert result[0]["action"] == "SEND_FILE_TO_USER"
    assert "workspace" in result[0]["message"]


def test_media_client_upload_media_returns_media_id(tmp_path):
    file_path = tmp_path / "report.pdf"
    file_path.write_text("pdf", encoding="utf-8")

    class FakeHttpClient:
        def post(self, url, **kwargs):
            assert url == "https://oapi.dingtalk.com/media/upload"
            assert kwargs["params"] == {"access_token": "token-1"}
            assert kwargs["data"] == {"type": "file"}
            assert kwargs["files"]["media"][0] == "report.pdf"

            class Response:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {"media_id": "media-1"}

            return Response()

    media = DingTalkMediaClient(
        access_token_getter=lambda: "token-1",
        http_client=FakeHttpClient(),
    )

    assert media.upload_media(str(file_path)) == "media-1"


def test_media_client_upload_media_raises_business_error(tmp_path):
    file_path = tmp_path / "report.pdf"
    file_path.write_text("pdf", encoding="utf-8")

    class FakeHttpClient:
        def post(self, url, **kwargs):
            class Response:
                def raise_for_status(self):
                    return None

                def json(self):
                    return {"errcode": 40035, "errmsg": "缺少参数 media"}

            return Response()

    media = DingTalkMediaClient(
        access_token_getter=lambda: "token-1",
        http_client=FakeHttpClient(),
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        media.upload_media(str(file_path))

    assert exc_info.value.code == "DINGTALK_MEDIA_UPLOAD_BUSINESS_ERROR"
    assert exc_info.value.details["errcode"] == 40035


def test_message_file_downloader_resolves_url_and_downloads_binary_content():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.url.path.endswith("/robot/messageFiles/download"):
            assert request.headers["x-acs-dingtalk-access-token"] == "token-1"
            assert json.loads(request.content.decode("utf-8")) == {
                "downloadCode": "download-code-1",
                "robotCode": "robot-code",
            }
            return httpx.Response(
                200,
                json={"code": "0", "data": {"downloadUrl": "https://files.example/img.jpg"}},
                request=request,
            )
        return httpx.Response(
            200,
            content=b"image-bytes",
            headers={"content-type": "image/jpeg"},
            request=request,
        )

    downloader = DingTalkMessageFileDownloader(
        robot_code="robot-code",
        access_token_getter=lambda: "token-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = downloader.download_attachment(
        {
            "file_name": "msg-rich-1-1.jpg",
            "download_code": "download-code-1",
            "source_attachment_id": "msg-rich-1:1",
        }
    )

    assert result.file_name == "msg-rich-1-1.jpg"
    assert result.content == b"image-bytes"
    assert result.content_type == "image/jpeg"
    assert [request.url.host for request in requests] == ["api.dingtalk.com", "files.example"]
