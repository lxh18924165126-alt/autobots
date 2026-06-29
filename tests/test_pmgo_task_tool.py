from datetime import datetime, timedelta, timezone

import httpx

from app.activation.hmac import sign_body
from app.core.config import Settings
from app.pmgo.client import PmgoBackendClient
from app.pmgo.extractor import (
    PmgoProjectCandidate,
    PmgoProjectExtraction,
    PmgoProjectExtractor,
)
from app.storage.db import get_engine, init_database
from app.storage.repositories import PmgoTaskRequestRepository
from app.tools.pmgo_task import create_pmgo_task

SHANGHAI_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


class FakePmgoClient:
    def __init__(self, projects=None) -> None:
        self.projects = projects or [
            {"projectId": "PROJECT-DEMO", "projectName": "研发效能平台示例项目"},
            {"projectId": "PROJECT-UNKNOWN", "projectName": "未知产品项目"},
        ]
        self.create_calls: list[dict] = []
        self.upload_calls: list[dict] = []

    def list_projects(self) -> list[dict]:
        return self.projects

    def create_work_item(self, payload: dict) -> dict:
        self.create_calls.append(payload)
        return {
            "workItem": {
                "workItemId": "WORK-ID-PMGO-1",
                "workItemNo": "TASK-2001",
                "projectId": payload["projectId"],
                "title": payload["title"],
                "status": "REVIEW",
            },
            "resolvedProject": {
                "projectId": payload["projectId"],
                "projectName": "研发效能平台示例项目",
                "resolvedBy": "MATCHED",
            },
            "taskUrl": "https://pmgo.example.test/projects/PROJECT-DEMO/iterations?workItemId=WORK-ID-PMGO-1",
            "idempotent": False,
        }

    def upload_work_item_attachment(
        self,
        *,
        work_item_id: str,
        file_name: str,
        content: bytes,
        source_attachment_id: str,
    ) -> dict:
        self.upload_calls.append(
            {
                "work_item_id": work_item_id,
                "file_name": file_name,
                "content": content,
                "source_attachment_id": source_attachment_id,
            }
        )
        return {"attachmentId": f"att-{len(self.upload_calls)}"}


class FakeDingTalkAttachmentDownloader:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.calls: list[dict] = []

    def download_attachment(self, attachment: dict) -> dict:
        self.calls.append(attachment)
        if self.fail:
            raise RuntimeError("download failed")
        return {
            "file_name": attachment.get("file_name") or "richtext-image-1.jpg",
            "content": b"fake-image-bytes",
            "content_type": "image/jpeg",
        }


class FakeExtractor:
    def __init__(self, extraction: PmgoProjectExtraction) -> None:
        self.extraction = extraction
        self.calls: list[dict] = []

    def extract(self, **kwargs) -> PmgoProjectExtraction:
        self.calls.append(kwargs)
        return self.extraction


def _candidate(project_id: str, project_name: str, score: float = 0.42) -> PmgoProjectCandidate:
    return PmgoProjectCandidate(
        project_id=project_id,
        project_name=project_name,
        score=score,
    )


def _settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        pmgo_backend_base_url="https://pmgo.example.test",
        pmgo_backend_hmac_key_id="bot-key",
        pmgo_backend_hmac_secret="bot-secret",
        pmgo_task_admin_user_ids="example_approver_userid_b,example_approver_userid_a",
        pmgo_task_admin_display_names="示例审批人 B,示例审批人 A",
        pmgo_task_unknown_project_id="PROJECT-UNKNOWN",
        pmgo_task_project_confidence_threshold=0.75,
        pmgo_task_pending_ttl_seconds=600,
        pmgo_task_allow_private=True,
    )


def _context(**overrides):
    context = {
        "msg_id": "msg-task-1",
        "message_text": "@机器人 请创建研发效能平台导出任务",
        "conversation_id": "cid-1",
        "conversation_type": "2",
        "conversation_title": "研发效能平台项目群",
        "user_id": "ding-user-1",
        "sender_staff_id": "ding-user-1",
        "sender_nick": "张三",
        "now": datetime(2026, 6, 17, 10, 0, tzinfo=SHANGHAI_TZ),
    }
    context.update(overrides)
    return context


def test_pmgo_project_extractor_returns_top_project_candidates():
    result = PmgoProjectExtractor().extract(
        message_text="@机器人 请创建考特斯PDM项目无纸化需求",
        conversation_title="研发需求群",
        projects=[
            {"projectId": "PROJECT-A", "projectName": "考特斯PDM项目"},
            {"projectId": "PROJECT-B", "projectName": "考特斯PDF项目"},
            {"projectId": "PROJECT-C", "projectName": "考特斯ERP项目"},
            {"projectId": "PROJECT-D", "projectName": "参数化平台项目"},
            {"projectId": "PROJECT-UNKNOWN", "projectName": "未知产品项目"},
        ],
    )

    assert result.project_id == "PROJECT-A"
    assert [candidate.project_id for candidate in result.candidates] == [
        "PROJECT-A",
        "PROJECT-B",
        "PROJECT-C",
    ]
    assert all(candidate.project_id != "PROJECT-UNKNOWN" for candidate in result.candidates)


def test_create_pmgo_task_creates_work_item_and_returns_group_and_admin_notifications(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id="PROJECT-DEMO",
            project_name="研发效能平台示例项目",
            confidence=0.91,
            reason="命中群名",
        )
    )

    result = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client, pmgo_extractor=extractor),
        settings=settings,
    )

    assert result.ok is True
    assert pmgo_client.create_calls[0]["title"] == "请创建研发效能平台导出任务"
    assert pmgo_client.create_calls[0]["projectId"] == "PROJECT-DEMO"
    assert pmgo_client.create_calls[0]["senderNick"] == "张三"
    assert pmgo_client.create_calls[0]["sourceConversationTitle"] == "研发效能平台项目群"
    assert [action.action for action in result.suggested_actions] == [
        "SESSION_REPLY",
        "PRIVATE_REPLY",
        "PRIVATE_REPLY",
    ]
    assert result.suggested_actions[0].at_user_ids == ["ding-user-1"]
    assert result.suggested_actions[1].target_user_id == "example_approver_userid_b"
    assert result.suggested_actions[2].target_user_id == "example_approver_userid_a"


def test_create_pmgo_task_lists_project_candidates_when_clarifying(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id="PROJECT-A",
            project_name="考特斯PDM项目",
            confidence=0.42,
            reason="低置信相似匹配",
            candidates=(
                _candidate("PROJECT-A", "考特斯PDM项目", 0.42),
                _candidate("PROJECT-B", "考特斯PDF项目", 0.38),
                _candidate("PROJECT-C", "考特斯ERP项目", 0.32),
            ),
        )
    )

    result = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client, pmgo_extractor=extractor),
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert "1. 考特斯PDM项目" in result.message
    assert "2. 考特斯PDF项目" in result.message
    assert "3. 考特斯ERP项目" in result.message
    assert result.suggested_actions[0].content == result.message

    engine = get_engine(settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        stored = PmgoTaskRequestRepository(session).get_by_msg_id("msg-task-1")
        assert stored is not None
        assert stored.project_candidates_json == [
            {"project_id": "PROJECT-A", "project_name": "考特斯PDM项目", "score": 0.42},
            {"project_id": "PROJECT-B", "project_name": "考特斯PDF项目", "score": 0.38},
            {"project_id": "PROJECT-C", "project_name": "考特斯ERP项目", "score": 0.32},
        ]


def test_create_pmgo_task_creates_from_pending_candidate_selection(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient(
        projects=[
            {"projectId": "PROJECT-A", "projectName": "考特斯PDM项目"},
            {"projectId": "PROJECT-B", "projectName": "考特斯PDF项目"},
            {"projectId": "PROJECT-UNKNOWN", "projectName": "未知产品项目"},
        ]
    )
    low_extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id="PROJECT-A",
            project_name="考特斯PDM项目",
            confidence=0.42,
            reason="低置信相似匹配",
            candidates=(
                _candidate("PROJECT-A", "考特斯PDM项目", 0.42),
                _candidate("PROJECT-B", "考特斯PDF项目", 0.38),
            ),
        )
    )

    first = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client, pmgo_extractor=low_extractor),
        settings=settings,
    )
    second = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-project-choice",
            message_text="选2",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
        ),
        settings=settings,
    )

    assert first.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert second.ok is True
    assert pmgo_client.create_calls[0]["projectId"] == "PROJECT-B"
    assert pmgo_client.create_calls[0]["sourceMessageId"] == "msg-task-1"
    assert pmgo_client.create_calls[0]["title"] == "请创建研发效能平台导出任务"

    engine = get_engine(settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        original = PmgoTaskRequestRepository(session).get_by_msg_id("msg-task-1")
        followup = PmgoTaskRequestRepository(session).get_by_msg_id("msg-project-choice")
        assert original is not None
        assert followup is not None
        assert original.project_id == "PROJECT-B"
        assert followup.project_name == "考特斯PDF项目"


def test_create_pmgo_task_asks_once_then_falls_back_unknown(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    low_extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id=None,
            project_name=None,
            confidence=0.2,
            reason="未命中",
        )
    )

    first = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client, pmgo_extractor=low_extractor),
        settings=settings,
    )
    assert first.ok is False
    assert first.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert pmgo_client.create_calls == []

    second = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-task-2",
            message_text="还是先记录一下",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
        ),
        settings=settings,
    )

    assert second.ok is True
    assert pmgo_client.create_calls[0]["projectId"] == "PROJECT-UNKNOWN"

    engine = get_engine(settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        original = PmgoTaskRequestRepository(session).get_by_msg_id("msg-task-1")
        assert original is not None
        assert original.status == "CREATED"

    third = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-task-3",
            message_text="还没识别出来的话再记一个",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
        ),
        settings=settings,
    )

    assert third.ok is False
    assert third.error_code == "PMGO_TASK_INTENT_LOW_CONFIDENCE"
    assert len(pmgo_client.create_calls) == 1


def test_create_pmgo_task_keeps_rich_text_picture_after_project_clarification(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    downloader = FakeDingTalkAttachmentDownloader()
    low_extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id=None,
            project_name=None,
            confidence=0.2,
            reason="未命中",
        )
    )

    first = create_pmgo_task(
        {},
        context=_context(
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
            dingtalk_attachments=[
                {
                    "kind": "image",
                    "source_attachment_id": "msg-rich-pending:3",
                    "file_name": "msg-rich-pending-3.jpg",
                    "download_code": "download-code-pending",
                }
            ],
        ),
        settings=settings,
    )
    followup = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-project-answer",
            message_text="还是先记录一下",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
            dingtalk_file_downloader=downloader,
        ),
        settings=settings,
    )

    assert first.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert followup.ok is True
    assert downloader.calls[0]["source_attachment_id"] == "msg-rich-pending:3"
    assert pmgo_client.upload_calls == [
        {
            "work_item_id": "WORK-ID-PMGO-1",
            "file_name": "msg-rich-pending-3.jpg",
            "content": b"fake-image-bytes",
            "source_attachment_id": "msg-rich-pending:3",
        }
    ]
    assert followup.data["attachment_uploads"]["success_count"] == 1


def test_create_pmgo_task_repeated_full_request_during_pending_asks_again(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    low_extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id=None,
            project_name=None,
            confidence=0.2,
            reason="未命中",
        )
    )

    first = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client, pmgo_extractor=low_extractor),
        settings=settings,
    )
    repeated = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-task-repeat",
            message_text="@机器人 请创建研发效能平台导出任务",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
        ),
        settings=settings,
    )

    assert first.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert repeated.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert pmgo_client.create_calls == []

    engine = get_engine(settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        repeat_record = PmgoTaskRequestRepository(session).get_by_msg_id("msg-task-repeat")
        assert repeat_record is not None
        assert repeat_record.status == "WAITING_PROJECT"


def test_create_pmgo_task_replayed_low_confidence_msg_keeps_asking_without_creating(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    low_extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id=None,
            project_name=None,
            confidence=0.2,
            reason="未命中",
        )
    )
    context = _context(pmgo_client=pmgo_client, pmgo_extractor=low_extractor)

    first = create_pmgo_task({}, context=context, settings=settings)
    replay = create_pmgo_task({}, context=context, settings=settings)

    assert first.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert replay.error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"
    assert pmgo_client.create_calls == []


def test_create_pmgo_task_rejects_non_task_intent(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()

    result = create_pmgo_task(
        {},
        context=_context(message_text="@机器人 这个系统怎么使用？", pmgo_client=pmgo_client),
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "PMGO_TASK_INTENT_LOW_CONFIDENCE"
    assert pmgo_client.create_calls == []


def test_create_pmgo_task_persists_created_result_for_msg_id(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()

    result = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client),
        settings=settings,
    )

    assert result.ok is True
    engine = get_engine(settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        stored = PmgoTaskRequestRepository(session).get_by_msg_id("msg-task-1")
        assert stored is not None
        assert stored.status == "CREATED"
        assert stored.pmgo_work_item_id == "WORK-ID-PMGO-1"


def test_create_pmgo_task_reuses_created_msg_id_without_recreating_or_renotifying(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    context = _context(pmgo_client=pmgo_client)

    first = create_pmgo_task({}, context=context, settings=settings)
    second = create_pmgo_task({}, context=context, settings=settings)

    assert first.ok is True
    assert second.ok is True
    assert len(pmgo_client.create_calls) == 1
    assert second.suggested_actions == []
    assert (
        second.data["task_url"]
        == "https://pmgo.example.test/projects/PROJECT-DEMO/iterations?workItemId=WORK-ID-PMGO-1"
    )


def test_create_pmgo_task_uses_stable_message_created_at_only_when_available(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()

    result_without_raw_time = create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client),
        settings=settings,
    )
    assert result_without_raw_time.ok is True
    assert "messageCreatedAt" not in pmgo_client.create_calls[0]

    pmgo_client_with_raw_time = FakePmgoClient()
    result_with_raw_time = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-task-with-time",
            pmgo_client=pmgo_client_with_raw_time,
            raw_payload={"createAt": 1781661600000},
        ),
        settings=settings,
    )

    assert result_with_raw_time.ok is True
    assert pmgo_client_with_raw_time.create_calls[0]["messageCreatedAt"].startswith(
        "2026-06-17T"
    )


def test_create_pmgo_task_uploads_rich_text_picture_after_work_item_created(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    downloader = FakeDingTalkAttachmentDownloader()

    result = create_pmgo_task(
        {},
        context=_context(
            pmgo_client=pmgo_client,
            dingtalk_file_downloader=downloader,
            dingtalk_attachments=[
                {
                    "kind": "image",
                    "source_attachment_id": "msg-rich-1:1",
                    "file_name": "msg-rich-1-1.jpg",
                    "download_code": "download-code-1",
                }
            ],
        ),
        settings=settings,
    )

    assert result.ok is True
    assert downloader.calls[0]["source_attachment_id"] == "msg-rich-1:1"
    assert pmgo_client.upload_calls == [
        {
            "work_item_id": "WORK-ID-PMGO-1",
            "file_name": "msg-rich-1-1.jpg",
            "content": b"fake-image-bytes",
            "source_attachment_id": "msg-rich-1:1",
        }
    ]
    assert result.data["attachment_uploads"]["success_count"] == 1
    assert result.data["attachment_uploads"]["failed_count"] == 0


def test_create_pmgo_task_keeps_work_item_when_attachment_upload_fails(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()

    result = create_pmgo_task(
        {},
        context=_context(
            pmgo_client=pmgo_client,
            dingtalk_file_downloader=FakeDingTalkAttachmentDownloader(fail=True),
            dingtalk_attachments=[
                {
                    "kind": "image",
                    "source_attachment_id": "msg-rich-1:1",
                    "file_name": "msg-rich-1-1.jpg",
                    "download_code": "download-code-1",
                }
            ],
        ),
        settings=settings,
    )

    assert result.ok is True
    assert len(pmgo_client.create_calls) == 1
    assert pmgo_client.upload_calls == []
    assert result.data["attachment_uploads"]["success_count"] == 0
    assert result.data["attachment_uploads"]["failed_count"] == 1
    assert "图片附件上传失败" in result.message


def test_create_pmgo_task_omits_current_message_time_when_answering_pending(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    low_extractor = FakeExtractor(
        PmgoProjectExtraction(
            project_id=None,
            project_name=None,
            confidence=0.2,
            reason="未命中",
        )
    )

    create_pmgo_task(
        {},
        context=_context(pmgo_client=pmgo_client, pmgo_extractor=low_extractor),
        settings=settings,
    )
    followup = create_pmgo_task(
        {},
        context=_context(
            msg_id="msg-followup-with-time",
            message_text="还是先记录一下",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
            raw_payload={"createAt": 1781661600000},
        ),
        settings=settings,
    )

    assert followup.ok is True
    assert pmgo_client.create_calls[0]["sourceMessageId"] == "msg-task-1"
    assert "messageCreatedAt" not in pmgo_client.create_calls[0]


def test_pmgo_backend_client_adds_hmac_headers_to_requests():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured[str(request.url)] = dict(request.headers)
        if request.url.path.endswith("/projects"):
            return httpx.Response(200, json={"code": 0, "data": {"items": []}}, request=request)
        return httpx.Response(
            200,
            json={"code": 0, "data": {"workItem": {"workItemId": "1"}}},
            request=request,
        )

    client = PmgoBackendClient(
        base_url="https://pmgo.example.test",
        key_id="bot-key",
        secret="bot-secret",
        now_func=lambda: datetime(2026, 6, 17, 10, 0, tzinfo=timezone.utc),
        nonce_factory=lambda: "nonce-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    assert client.list_projects() == []
    headers = captured["https://pmgo.example.test/api/v1/integrations/dingtalk/projects"]
    assert headers["x-yuxi-key-id"] == "bot-key"
    assert headers["x-yuxi-timestamp"] == "1781690400"
    assert headers["x-yuxi-nonce"] == "nonce-1"
    assert headers["x-yuxi-signature"]


def test_pmgo_backend_client_uploads_attachment_with_binary_body_hmac():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["path"] = request.url.raw_path.decode("ascii")
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content
        return httpx.Response(
            200,
            json={"code": 0, "data": {"attachmentId": "att-1"}},
            request=request,
        )

    client = PmgoBackendClient(
        base_url="https://pmgo.example.test",
        key_id="bot-key",
        secret="bot-secret",
        now_func=lambda: datetime(2026, 6, 17, 10, 0, tzinfo=timezone.utc),
        nonce_factory=lambda: "nonce-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = client.upload_work_item_attachment(
        work_item_id="WORK-ID-PMGO-1",
        file_name="截图 1.jpg",
        content=b"fake-image-bytes",
        source_attachment_id="msg-rich-1:1",
    )

    assert result == {"attachmentId": "att-1"}
    assert (
        captured["path"]
        == "/api/v1/integrations/dingtalk/work-items/WORK-ID-PMGO-1/attachments/upload"
        "?fileName=%E6%88%AA%E5%9B%BE%201.jpg&sourceAttachmentId=msg-rich-1%3A1"
    )
    assert captured["body"] == b"fake-image-bytes"
    assert captured["headers"]["content-type"] == "application/octet-stream"
    assert captured["headers"]["x-yuxi-signature"] == sign_body(
        method="POST",
        path=captured["path"],
        timestamp="1781690400",
        nonce="nonce-1",
        body=b"fake-image-bytes",
        secret="bot-secret",
    )
