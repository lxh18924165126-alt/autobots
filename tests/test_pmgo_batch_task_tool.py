from datetime import datetime, timedelta, timezone

from app.agent.confirmation import ConfirmationManager
from app.core.config import Settings
from app.pmgo.extractor import PmgoProjectExtraction
from app.policy.loader import PolicyLoader
from app.storage.db import get_engine, init_database
from app.storage.repositories import PmgoTaskBatchRepository, TaskRepository
from app.tools.pmgo_task_batch import create_pmgo_task_batch

SHANGHAI_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


class FakePmgoClient:
    def __init__(self, *, fail_titles: set[str] | None = None) -> None:
        self.projects = [
            {"projectId": "PROJECT-DEMO", "projectName": "研发效能平台示例项目"},
            {"projectId": "PROJECT-UNKNOWN", "projectName": "未知产品项目"},
        ]
        self.create_calls: list[dict] = []
        self.fail_titles = fail_titles or set()

    def list_projects(self) -> list[dict]:
        return self.projects

    def create_work_item(self, payload: dict) -> dict:
        self.create_calls.append(payload)
        if payload["title"] in self.fail_titles:
            from app.pmgo.client import PmgoBackendError

            raise PmgoBackendError("create failed", details={"title": payload["title"]})
        index = len(self.create_calls)
        return {
            "workItem": {
                "workItemId": f"WORK-ID-{index}",
                "workItemNo": f"TASK-20{index:02d}",
                "projectId": payload["projectId"],
                "title": payload["title"],
            },
            "taskUrl": f"https://pmgo.example.test/tasks/WORK-ID-{index}",
        }


class FakeExtractor:
    def __init__(self, extraction: PmgoProjectExtraction) -> None:
        self.extraction = extraction
        self.calls: list[dict] = []

    def extract(self, **kwargs) -> PmgoProjectExtraction:
        self.calls.append(kwargs)
        return self.extraction


class FakeSplitter:
    def __init__(self, items: list[dict[str, str]]) -> None:
        self.items = items
        self.calls: list[str] = []

    def split(self, text: str) -> list[dict[str, str]]:
        self.calls.append(text)
        return self.items


def _settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        pmgo_backend_base_url="https://pmgo.example.test",
        pmgo_backend_hmac_key_id="bot-key",
        pmgo_backend_hmac_secret="bot-secret",
        pmgo_task_unknown_project_id="PROJECT-UNKNOWN",
        pmgo_task_project_confidence_threshold=0.75,
        pmgo_task_pending_ttl_seconds=600,
        pmgo_batch_task_max_items=30,
        pmgo_batch_task_max_text_chars=12000,
    )


def _confirmation_manager(settings: Settings) -> ConfirmationManager:
    policy = PolicyLoader.from_files("config/policy.yaml", "config/groups.yaml")
    return ConfirmationManager(settings=settings, policy=policy)


def _context(settings: Settings, **overrides):
    context = {
        "msg_id": "msg-batch-1",
        "message_text": "@机器人 批量创建任务：\n1. 导出报表支持筛选\n2. 登录失败提示优化",
        "conversation_id": "cid-1",
        "conversation_type": "2",
        "conversation_title": "研发效能平台项目群",
        "user_id": "ding-user-1",
        "sender_staff_id": "ding-user-1",
        "sender_nick": "张三",
        "now": datetime(2026, 6, 18, 10, 0, tzinfo=SHANGHAI_TZ),
        "confirmation_manager": _confirmation_manager(settings),
    }
    context.update(overrides)
    return context


def test_create_pmgo_task_batch_preview_creates_confirmation_without_pmgo_create(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()

    result = create_pmgo_task_batch(
        {},
        context=_context(
            settings,
            pmgo_client=pmgo_client,
            pmgo_extractor=FakeExtractor(
                PmgoProjectExtraction("PROJECT-DEMO", "研发效能平台示例项目", 0.95, "命中群名")
            ),
            pmgo_batch_splitter=FakeSplitter(
                [
                    {"title": "导出报表支持筛选", "description": "导出报表支持筛选"},
                    {"title": "登录失败提示优化", "description": "登录失败提示优化"},
                ]
            ),
        ),
        settings=settings,
    )

    assert result.ok is True
    assert "请确认是否创建以下 2 条 PMGO 任务" in result.message
    assert "确认创建请回复：@机器人 确认" in result.message
    assert "取消请回复：@机器人 取消" in result.message
    assert "多个待确认任务" in result.message
    assert "@机器人 确认 task-" in result.message
    assert pmgo_client.create_calls == []

    engine = get_engine(settings.database_url)
    with PmgoTaskBatchRepository.session_scope(engine) as session:
        batch = PmgoTaskBatchRepository(session).get_by_msg_id("msg-batch-1")
        assert batch is not None
        assert batch.status == "WAITING_CONFIRMATION"
        assert batch.confirmation_task_no

    with TaskRepository.session_scope(engine) as session:
        task = TaskRepository(session).get_by_task_no(batch.confirmation_task_no)
        assert task.tool_name == "create_pmgo_task_batch"
        assert task.tool_args_json["mode"] == "create"
        assert task.tool_args_json["batch_no"] == batch.batch_no


def test_create_pmgo_task_batch_private_preview_uses_plain_confirmation(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)

    result = create_pmgo_task_batch(
        {},
        context=_context(
            settings,
            conversation_type="1",
            conversation_id="private-conv-1",
            conversation_title=None,
            pmgo_client=FakePmgoClient(),
            pmgo_extractor=FakeExtractor(
                PmgoProjectExtraction("PROJECT-DEMO", "研发效能平台示例项目", 0.95, "命中私聊")
            ),
            pmgo_batch_splitter=FakeSplitter(
                [{"title": "登录失败提示优化", "description": "登录失败提示优化"}]
            ),
        ),
        settings=settings,
    )

    assert result.ok is True
    assert "确认创建请回复：确认" in result.message
    assert "取消请回复：取消" in result.message
    assert "@机器人 确认" not in result.message


def test_create_pmgo_task_batch_confirm_creates_items_and_returns_links(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()

    preview = create_pmgo_task_batch(
        {},
        context=_context(
            settings,
            pmgo_client=pmgo_client,
            pmgo_extractor=FakeExtractor(
                PmgoProjectExtraction("PROJECT-DEMO", "研发效能平台示例项目", 0.95, "命中群名")
            ),
            pmgo_batch_splitter=FakeSplitter(
                [
                    {"title": "导出报表支持筛选", "description": "导出报表支持筛选"},
                    {"title": "登录失败提示优化", "description": "登录失败提示优化"},
                ]
            ),
        ),
        settings=settings,
    )
    batch_no = preview.data["batch_no"]

    confirmed = create_pmgo_task_batch(
        {"mode": "create", "batch_no": batch_no},
        context=_context(settings, msg_id="msg-confirm-1", pmgo_client=pmgo_client),
        settings=settings,
    )

    assert confirmed.ok is True
    assert "批量创建完成：成功 2 条，失败 0 条" in confirmed.message
    assert "TASK-2001" in confirmed.message
    assert "https://pmgo.example.test/tasks/WORK-ID-1" in confirmed.message
    assert pmgo_client.create_calls[0]["externalEventId"].endswith(f":{batch_no}:1")
    assert pmgo_client.create_calls[1]["externalEventId"].endswith(f":{batch_no}:2")


def test_create_pmgo_task_batch_retry_after_partial_failure_skips_created_items(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    failing_client = FakePmgoClient(fail_titles={"登录失败提示优化"})

    preview = create_pmgo_task_batch(
        {},
        context=_context(
            settings,
            pmgo_client=failing_client,
            pmgo_extractor=FakeExtractor(
                PmgoProjectExtraction("PROJECT-DEMO", "研发效能平台示例项目", 0.95, "命中群名")
            ),
            pmgo_batch_splitter=FakeSplitter(
                [
                    {"title": "导出报表支持筛选", "description": "导出报表支持筛选"},
                    {"title": "登录失败提示优化", "description": "登录失败提示优化"},
                ]
            ),
        ),
        settings=settings,
    )
    batch_no = preview.data["batch_no"]

    first_confirm = create_pmgo_task_batch(
        {"mode": "create", "batch_no": batch_no},
        context=_context(settings, msg_id="msg-confirm-1", pmgo_client=failing_client),
        settings=settings,
    )
    assert first_confirm.ok is False
    assert "成功 1 条，失败 1 条" in first_confirm.message

    retry_client = FakePmgoClient()
    retry = create_pmgo_task_batch(
        {"mode": "create", "batch_no": batch_no},
        context=_context(settings, msg_id="msg-confirm-2", pmgo_client=retry_client),
        settings=settings,
    )

    assert retry.ok is True
    assert len(retry_client.create_calls) == 1
    assert retry_client.create_calls[0]["title"] == "登录失败提示优化"
    assert "TASK-2001" in retry.message


def test_create_pmgo_task_batch_low_project_confidence_asks_then_falls_back_unknown(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    pmgo_client = FakePmgoClient()
    low_extractor = FakeExtractor(PmgoProjectExtraction(None, None, 0.2, "未命中"))

    first = create_pmgo_task_batch(
        {},
        context=_context(settings, pmgo_client=pmgo_client, pmgo_extractor=low_extractor),
        settings=settings,
    )
    assert first.ok is False
    assert first.error_code == "PMGO_BATCH_PROJECT_NEEDS_CLARIFICATION"

    second = create_pmgo_task_batch(
        {},
        context=_context(
            settings,
            msg_id="msg-batch-project-answer",
            message_text="还是识别不到的项目",
            pmgo_client=pmgo_client,
            pmgo_extractor=low_extractor,
            pmgo_batch_splitter=FakeSplitter(
                [{"title": "导出报表支持筛选", "description": "导出报表支持筛选"}]
            ),
        ),
        settings=settings,
    )

    assert second.ok is True
    assert second.data["project_id"] == "PROJECT-UNKNOWN"
    assert "未知产品项目" in second.message


def test_create_pmgo_task_batch_rejects_oversized_input(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)

    result = create_pmgo_task_batch(
        {},
        context=_context(settings, message_text="x" * 12001),
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "PMGO_BATCH_TEXT_TOO_LONG"
