from datetime import datetime, timedelta, timezone

import httpx

from app.activation.client import ActivationBackendClient, ActivationBackendError
from app.activation.extractor import (
    ActivationApplicationExtraction,
    ActivationExtractionError,
)
from app.core.config import Settings
from app.dingtalk.errors import DingTalkApiError
from app.storage.db import get_engine, init_database
from app.storage.repositories import ActivationCodeRequestRepository
from app.tools.activation_code import apply_activation_code

SHANGHAI_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")


class FakeEnterpriseUser:
    def __init__(self, *, user_id: str, union_id: str, name: str | None = None) -> None:
        self.user_id = user_id
        self.union_id = union_id
        self.name = name or f"name-{user_id}"


class FakeContactClient:
    def __init__(self, user_union_ids: dict[str, str]) -> None:
        self.user_union_ids = user_union_ids
        self.user_ids: list[str] = []

    def get_user_by_user_id(self, user_id: str) -> FakeEnterpriseUser:
        self.user_ids.append(user_id)
        return FakeEnterpriseUser(user_id=user_id, union_id=self.user_union_ids[user_id])


class FakeTodoResult:
    def __init__(self, task_id: str, request_id: str) -> None:
        self.task_id = task_id
        self.created_time = 1781604000000
        self.request_id = request_id


class FakeWorkTodoClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create_work_task(self, **kwargs):
        self.calls.append(kwargs)
        return FakeTodoResult(
            task_id=f"todo-task-{len(self.calls)}",
            request_id=f"todo-req-{len(self.calls)}",
        )


class FailingWorkTodoClient:
    def __init__(self) -> None:
        self.calls: list[dict] = []

    def create_work_task(self, **kwargs):
        self.calls.append(kwargs)
        raise DingTalkApiError(
            code="DINGTALK_TODO_ERROR",
            message="todo create failed",
        )


class FakeActivationBackendClient:
    def __init__(
        self,
        *,
        projects: list[str],
        approval_url: str = "https://activation.example.com/approval/REQ-1?token=secret-token",
    ) -> None:
        self.projects = projects
        self.approval_url = approval_url
        self.list_calls = 0
        self.approval_calls: list[dict] = []

    def list_projects(self) -> list[str]:
        self.list_calls += 1
        return self.projects

    def create_approval_request(self, payload: dict) -> dict:
        self.approval_calls.append(payload)
        return {
            "external_request_id": "external-req-1",
            "approval_url": self.approval_url,
        }


class FakeActivationExtractor:
    def __init__(
        self,
        extraction: ActivationApplicationExtraction | None = None,
        *,
        error: ActivationExtractionError | None = None,
    ) -> None:
        self.extraction = extraction
        self.error = error
        self.calls: list[dict] = []

    def extract(self, **kwargs) -> ActivationApplicationExtraction:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        assert self.extraction is not None
        return self.extraction


class FakeEnterpriseAccessTokenGetter:
    def __init__(self, token: str = "enterprise-access-1") -> None:
        self.token = token
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        return self.token


def _settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'bot.db'}",
        workspace_dir=str(tmp_path / "workspace"),
        public_base_url="https://bot.example.com",
        dingtalk_action_dry_run=True,
        activation_backend_base_url="https://activation.example.com",
        activation_backend_hmac_key_id="bot-key",
        activation_backend_hmac_secret="bot-secret",
        activation_callback_hmac_key_id="backend-key",
        activation_callback_hmac_secret="backend-secret",
        activation_approval_user_ids="huang-bin,liu-xuhui",
        activation_approval_display_names="示例审批人 A,示例审批人 B",
        activation_default_valid_days=365 * 30,
    )


def _context(
    *,
    activation_client: FakeActivationBackendClient,
    activation_extractor: FakeActivationExtractor | None = None,
    contact_client: FakeContactClient | None = None,
    todo_client: FakeWorkTodoClient | None = None,
    conversation_type: str = "2",
    conversation_id: str = "cid-1",
    open_conversation_id: str | None = "open-cid-1",
    now: datetime | None = None,
    message_text: str | None = None,
) -> dict:
    context = {
        "msg_id": "msg-apply-1",
        "conversation_id": conversation_id,
        "conversation_type": conversation_type,
        "open_conversation_id": open_conversation_id,
        "user_id": "applicant-1",
        "sender_nick": "申请人",
        "now": now or datetime(2026, 6, 16, 9, 30, tzinfo=SHANGHAI_TZ),
        "activation_client": activation_client,
        "contact_client": contact_client
        or FakeContactClient({"huang-bin": "union-huang", "liu-xuhui": "union-liu"}),
        "todo_client": todo_client or FakeWorkTodoClient(),
        "enterprise_access_token_getter": FakeEnterpriseAccessTokenGetter(),
    }
    if activation_extractor is not None:
        context["activation_extractor"] = activation_extractor
    if message_text is not None:
        context["message_text"] = message_text
    return context


def test_apply_activation_code_rejects_all_or_unknown_project(tmp_path):
    settings = _settings(tmp_path)

    for project_name in ("全部", "不存在项目"):
        activation_client = FakeActivationBackendClient(projects=["全部", "项目A"])
        result = apply_activation_code(
            {"project_name": project_name, "reason": "客户续费"},
            context=_context(activation_client=activation_client),
            settings=settings,
        )

        assert result.ok is False
        assert result.error_code == "ACTIVATION_PROJECT_INVALID"
        assert activation_client.approval_calls == []


def test_apply_activation_code_defaults_quantity_to_one_and_rejects_over_limit(tmp_path):
    settings = _settings(tmp_path)
    activation_client = FakeActivationBackendClient(projects=["全部", "项目A"])
    todo_client = FakeWorkTodoClient()

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户试用"},
        context=_context(activation_client=activation_client, todo_client=todo_client),
        settings=settings,
    )

    assert result.ok is True
    assert activation_client.approval_calls[0]["quantity"] == 1
    assert len(todo_client.calls) == 2

    too_many_client = FakeActivationBackendClient(projects=["全部", "项目A"])
    too_many = apply_activation_code(
        {"project_name": "项目A", "reason": "客户试用", "quantity": 21},
        context=_context(activation_client=too_many_client),
        settings=settings,
    )

    assert too_many.ok is False
    assert too_many.error_code == "ACTIVATION_QUANTITY_INVALID"
    assert too_many_client.approval_calls == []


def test_apply_activation_code_extracts_schema_from_message_after_project_list(tmp_path):
    settings = _settings(tmp_path)
    activation_client = FakeActivationBackendClient(projects=["全部", "项目A", "项目B"])
    extractor = FakeActivationExtractor(
        ActivationApplicationExtraction(
            applicant="申请人",
            project_name="项目B",
            reason="客户新增授权",
            quantity=3,
            applied_at="2026-06-16T09:30:00+08:00",
        )
    )
    todo_client = FakeWorkTodoClient()

    result = apply_activation_code(
        {},
        context=_context(
            activation_client=activation_client,
            activation_extractor=extractor,
            todo_client=todo_client,
            message_text="@机器人 申请项目B激活码3个，客户新增授权",
        ),
        settings=settings,
    )

    assert result.ok is True
    assert activation_client.list_calls == 1
    assert extractor.calls[0]["allowed_projects"] == ["项目A", "项目B"]
    approval_payload = activation_client.approval_calls[0]
    assert approval_payload["project_name"] == "项目B"
    assert approval_payload["reason"] == "客户新增授权"
    assert approval_payload["quantity"] == 3
    assert len(todo_client.calls) == 2


def test_apply_activation_code_clarifies_when_llm_extraction_fails(tmp_path):
    settings = _settings(tmp_path)
    activation_client = FakeActivationBackendClient(projects=["全部", "项目A"])
    extractor = FakeActivationExtractor(
        error=ActivationExtractionError("bad output", details={"reason": "invalid_json"})
    )

    result = apply_activation_code(
        {},
        context=_context(
            activation_client=activation_client,
            activation_extractor=extractor,
            message_text="@机器人 帮我申请一下",
        ),
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "ACTIVATION_EXTRACTION_FAILED"
    assert activation_client.approval_calls == []


def test_apply_activation_code_allows_group_request_without_open_conversation_id(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    activation_client = FakeActivationBackendClient(projects=["全部", "项目A"])
    todo_client = FakeWorkTodoClient()

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户续费"},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
            open_conversation_id="",
        ),
        settings=settings,
    )

    assert result.ok is True
    assert activation_client.list_calls == 1
    assert len(activation_client.approval_calls) == 1
    assert len(todo_client.calls) == 2
    approval_payload = activation_client.approval_calls[0]
    assert approval_payload["conversation_id"] == "cid-1"
    assert approval_payload["open_conversation_id"] is None
    assert [action.action for action in result.suggested_actions] == [
        "SESSION_REPLY",
        "PRIVATE_REPLY",
        "PRIVATE_REPLY",
    ]
    assert result.suggested_actions[0].at_user_ids == ["huang-bin"]

    engine = get_engine(settings.database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_msg_id("msg-apply-1")
        assert stored is not None
        assert stored.open_conversation_id == ""
        assert stored.status == "PENDING"


def test_apply_activation_code_allows_private_request_without_open_conversation_id(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    activation_client = FakeActivationBackendClient(projects=["全部", "项目A"])
    todo_client = FakeWorkTodoClient()

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "私聊申请授权"},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
            conversation_type="1",
            conversation_id="private-cid-1",
            open_conversation_id=None,
        ),
        settings=settings,
    )

    assert result.ok is True
    assert activation_client.list_calls == 1
    assert len(activation_client.approval_calls) == 1
    assert len(todo_client.calls) == 2
    approval_payload = activation_client.approval_calls[0]
    assert approval_payload["conversation_id"] == "private-cid-1"
    assert approval_payload["open_conversation_id"] is None

    engine = get_engine(settings.database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_msg_id("msg-apply-1")
        assert stored is not None
        assert stored.conversation_id == "private-cid-1"
        assert stored.open_conversation_id == ""
        assert stored.status == "PENDING"


def test_apply_activation_code_creates_approval_todos_and_safe_group_reply(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    activation_client = FakeActivationBackendClient(
        projects=["全部", "项目A"],
        approval_url="https://activation.example.com/approval/REQ-1?token=approval-token-secret",
    )
    todo_client = FakeWorkTodoClient()
    now = datetime(2026, 6, 16, 17, 59, 59, tzinfo=SHANGHAI_TZ)

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户扩容", "quantity": 2},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
            now=now,
        ),
        settings=settings,
    )

    assert result.ok is True
    assert result.message == "已收到激活码申请，已通知示例审批人 A审批。"
    assert "approval-token-secret" not in result.message
    assert "approval-token-secret" not in str(result.data)
    approval_payload = activation_client.approval_calls[0]
    assert approval_payload["project_name"] == "项目A"
    assert approval_payload["reason"] == "客户扩容"
    assert approval_payload["quantity"] == 2
    assert approval_payload["requester"] == "申请人"
    assert approval_payload["project"] == "项目A"
    assert approval_payload["count"] == 2
    assert approval_payload["valid_days"] == 365 * 30
    assert approval_payload["applied_at"].startswith("2026-06-16T17:59:59")
    assert approval_payload["due_time"].startswith("2026-06-16T18:00:00")
    assert approval_payload["callback_url"] == "https://bot.example.com/activation-code/approval-result"
    assert len(todo_client.calls) == 2
    assert todo_client.calls[0]["subject"] == "激活码申请审批：项目A"
    assert todo_client.calls[0]["due_time_ms"] == 1781604000000
    assert todo_client.calls[0]["detail_url"].endswith("token=approval-token-secret")

    engine = get_engine(settings.database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_request_no(
            result.data["request_no"]
        )
        assert stored is not None
        assert stored.msg_id == "msg-apply-1"
        assert stored.open_conversation_id == "open-cid-1"
        assert stored.sender_staff_id == "applicant-1"
        assert stored.sender_nick == "申请人"
        assert stored.project_name == "项目A"
        assert stored.quantity == 2
        assert stored.external_request_id == "external-req-1"
        assert stored.status == "PENDING"
        assert stored.notification_status == "PENDING"
        assert "approval-token-secret" not in stored.approval_url_redacted
        assert stored.todo_tasks_json[0]["source_id"].startswith("activation-approval-")


def test_apply_activation_code_uses_internal_result_callback_url_when_configured(tmp_path):
    settings = _settings(tmp_path)
    settings.activation_result_callback_url = (
        "http://127.0.0.1:16498/activation-code/approval-result"
    )
    init_database(settings)
    activation_client = FakeActivationBackendClient(projects=["项目A"])

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户扩容"},
        context=_context(activation_client=activation_client),
        settings=settings,
    )

    assert result.ok is True
    assert activation_client.approval_calls[0]["callback_url"] == (
        "http://127.0.0.1:16498/activation-code/approval-result"
    )


def test_apply_activation_code_group_reply_mentions_only_huang_and_private_notifies_absent_approver(
    tmp_path,
):
    settings = _settings(tmp_path)
    init_database(settings)
    activation_client = FakeActivationBackendClient(projects=["项目A"])
    todo_client = FakeWorkTodoClient()

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户扩容"},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
        )
        | {"group_settings": {"member_user_ids": ["huang-bin"]}},
        settings=settings,
    )

    assert result.ok is True
    assert result.message == "已收到激活码申请，已通知示例审批人 A审批。"
    assert [action.action for action in result.suggested_actions] == [
        "SESSION_REPLY",
        "PRIVATE_REPLY",
    ]
    assert result.suggested_actions[0].content == "已收到激活码申请，已通知示例审批人 A审批。"
    assert result.suggested_actions[0].at_user_ids == ["huang-bin"]
    assert result.suggested_actions[1].target_user_id == "liu-xuhui"
    assert result.suggested_actions[1].content == (
        "收到激活码审批待办：申请人申请人，项目项目A，数量1，请及时审批。"
    )


def test_apply_activation_code_private_request_does_not_add_approver_notification_actions(
    tmp_path,
):
    settings = _settings(tmp_path)
    init_database(settings)
    activation_client = FakeActivationBackendClient(projects=["项目A"])
    todo_client = FakeWorkTodoClient()

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户扩容"},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
            conversation_type="1",
            conversation_id="private-cid-1",
            open_conversation_id=None,
        ),
        settings=settings,
    )

    assert result.ok is True
    assert result.message == "已收到激活码申请，已通知示例审批人 A审批。"
    assert result.suggested_actions == []


def test_apply_activation_code_keeps_local_request_when_todo_creation_fails(tmp_path):
    settings = _settings(tmp_path)
    init_database(settings)
    activation_client = FakeActivationBackendClient(projects=["全部", "项目A"])
    todo_client = FailingWorkTodoClient()

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户扩容", "quantity": 2},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
        ),
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "ACTIVATION_TODO_CREATE_FAILED"
    assert len(activation_client.approval_calls) == 1
    engine = get_engine(settings.database_url)
    with ActivationCodeRequestRepository.session_scope(engine) as session:
        stored = ActivationCodeRequestRepository(session).get_by_msg_id("msg-apply-1")
        assert stored is not None
        assert stored.request_no == activation_client.approval_calls[0]["request_no"]
        assert stored.project_name == "项目A"
        assert stored.notification_status == "FAILED"


def test_apply_activation_code_due_time_rolls_to_next_day_at_18(tmp_path):
    settings = _settings(tmp_path)
    activation_client = FakeActivationBackendClient(projects=["项目A"])
    todo_client = FakeWorkTodoClient()
    now = datetime(2026, 6, 16, 18, 0, 0, tzinfo=SHANGHAI_TZ)

    result = apply_activation_code(
        {"project_name": "项目A", "reason": "客户续费"},
        context=_context(
            activation_client=activation_client,
            todo_client=todo_client,
            now=now,
        ),
        settings=settings,
    )

    assert result.ok is True
    assert activation_client.approval_calls[0]["due_time"].startswith("2026-06-17T18:00:00")


def test_activation_backend_client_adds_hmac_headers_to_create_request():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content
        return httpx.Response(200, json={"external_request_id": "ext-1"})

    fixed_now = datetime(2026, 6, 16, 9, 30, tzinfo=SHANGHAI_TZ)
    client = ActivationBackendClient(
        base_url="https://activation.example.com",
        key_id="bot-key",
        secret="bot-secret",
        now_func=lambda: fixed_now,
        nonce_factory=lambda: "nonce-1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    result = client.create_approval_request({"request_no": "REQ-1", "project_name": "项目A"})

    assert result["external_request_id"] == "ext-1"
    assert captured["url"] == "https://activation.example.com/py/activecode/approval_requests"
    assert captured["headers"]["x-yuxi-key-id"] == "bot-key"
    assert captured["headers"]["x-yuxi-timestamp"] == "1781573400"
    assert captured["headers"]["x-yuxi-nonce"] == "nonce-1"
    assert captured["headers"]["x-yuxi-signature"]
    assert b"REQ-1" in captured["body"]


def test_activation_backend_client_includes_error_response_details():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            500,
            json={"success": False, "msg": "HMAC配置缺失"},
            request=request,
        )

    client = ActivationBackendClient(
        base_url="https://activation.example.com",
        key_id="bot-key",
        secret="bot-secret",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )

    try:
        client.list_projects()
    except ActivationBackendError as exc:
        assert exc.details["status_code"] == 500
        assert exc.details["response_msg"] == "HMAC配置缺失"
    else:
        raise AssertionError("expected ActivationBackendError")
