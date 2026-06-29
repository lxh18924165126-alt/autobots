from datetime import datetime, timezone

from app.core.config import Settings
from app.dingtalk.errors import DingTalkApiError
from app.tools.approval_todo import create_private_approval_todo


class FakeEnterpriseUser:
    def __init__(self, *, user_id: str, union_id: str) -> None:
        self.user_id = user_id
        self.union_id = union_id
        self.name = f"name-{user_id}"


class FakeContactClient:
    def __init__(
        self,
        user_union_ids: dict[str, str],
        *,
        fail_user_id: str | None = None,
    ) -> None:
        self.user_union_ids = user_union_ids
        self.fail_user_id = fail_user_id
        self.user_ids: list[str] = []

    def get_user_by_user_id(self, user_id: str) -> FakeEnterpriseUser:
        self.user_ids.append(user_id)
        if user_id == self.fail_user_id or user_id not in self.user_union_ids:
            raise DingTalkApiError(
                code="DINGTALK_CONTACT_PAYLOAD_ERROR",
                message="钉钉用户详情响应缺少 unionId",
                details={"request_id": "req-contact-failed"},
            )
        return FakeEnterpriseUser(user_id=user_id, union_id=self.user_union_ids[user_id])


class FakeTodoResult:
    def __init__(self, task_id: str, request_id: str) -> None:
        self.task_id = task_id
        self.created_time = 1781165100000
        self.request_id = request_id


class FakeWorkTodoClient:
    def __init__(self, *, fail_union_id: str | None = None) -> None:
        self.calls: list[dict] = []
        self.fail_union_id = fail_union_id

    def create_work_task(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs["creator_union_id"] == self.fail_union_id:
            raise DingTalkApiError(
                code="DINGTALK_API_BUSINESS_ERROR",
                message="钉钉 API 业务错误",
                details={"code": "InvalidUser", "request_id": "req-failed"},
            )
        return FakeTodoResult(
            task_id=f"task-{len(self.calls)}",
            request_id=f"req-{len(self.calls)}",
        )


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
    )


def test_approval_todo_tool_creates_work_todo_for_current_user(tmp_path):
    settings = _settings(tmp_path)
    now = datetime(2026, 6, 10, 8, 0, tzinfo=timezone.utc)
    contact_client = FakeContactClient(
        {
            "example_approver_userid_a": "union-1",
            "example_approver_userid_b": "union-2",
        }
    )
    todo_client = FakeWorkTodoClient()
    access_token_getter = FakeEnterpriseAccessTokenGetter()

    result = create_private_approval_todo(
        {},
        context={
            "now": now,
            "user_id": "example_approver_userid_b",
            "contact_client": contact_client,
            "todo_client": todo_client,
            "enterprise_access_token_getter": access_token_getter,
        },
        settings=settings,
    )

    assert result.ok is True
    assert result.error_code is None
    assert result.message == "已创建 1 个工作待办：私聊审批测试"
    assert contact_client.user_ids == ["example_approver_userid_b"]
    assert access_token_getter.calls == 1
    assert todo_client.calls == [
        {
            "access_token": "enterprise-access-1",
            "creator_union_id": "union-2",
            "executor_union_ids": ["union-2"],
            "subject": "私聊审批测试",
            "description": "私聊审批测试",
            "due_time_ms": 1781164800000,
            "detail_url": (
                "https://bot.example.com/dingtalk/auth/work-detail/"
                "approval-todo-example_approver_userid_b-1781078400000"
            ),
            "source_id": "approval-todo-example_approver_userid_b-1781078400000",
        },
    ]
    assert result.data["created"] == [
        {
            "user_id": "example_approver_userid_b",
            "union_id": "union-2",
            "task_id": "task-1",
            "request_id": "req-1",
            "detail_url": (
                "https://bot.example.com/dingtalk/auth/work-detail/"
                "approval-todo-example_approver_userid_b-1781078400000"
            ),
        },
    ]


def test_approval_todo_tool_falls_back_to_configured_targets_without_current_user(tmp_path):
    settings = _settings(tmp_path)
    now = datetime(2026, 6, 10, 8, 0, tzinfo=timezone.utc)
    contact_client = FakeContactClient(
        {
            "example_approver_userid_a": "union-1",
            "example_approver_userid_b": "union-2",
        }
    )
    todo_client = FakeWorkTodoClient()

    result = create_private_approval_todo(
        {},
        context={
            "now": now,
            "contact_client": contact_client,
            "todo_client": todo_client,
            "enterprise_access_token_getter": FakeEnterpriseAccessTokenGetter(),
        },
        settings=settings,
    )

    assert result.ok is True
    assert result.message == "已创建 2 个工作待办：私聊审批测试"
    assert contact_client.user_ids == ["example_approver_userid_a", "example_approver_userid_b"]


def test_approval_todo_tool_reports_contact_lookup_failure(tmp_path):
    settings = _settings(tmp_path)
    settings.approval_todo_target_user_ids = "example_approver_userid_a"
    now = datetime(2026, 6, 10, 8, 0, tzinfo=timezone.utc)
    contact_client = FakeContactClient({}, fail_user_id="example_approver_userid_a")
    todo_client = FakeWorkTodoClient()

    result = create_private_approval_todo(
        {},
        context={
            "now": now,
            "contact_client": contact_client,
            "todo_client": todo_client,
            "enterprise_access_token_getter": FakeEnterpriseAccessTokenGetter(),
        },
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "TODO_CREATE_FAILED"
    assert result.data["failed"] == [
        {
            "user_id": "example_approver_userid_a",
            "error_code": "DINGTALK_CONTACT_PAYLOAD_ERROR",
            "details": {"request_id": "req-contact-failed"},
        }
    ]
    assert todo_client.calls == []


def test_approval_todo_tool_reports_partial_failure_without_token_values(tmp_path):
    settings = _settings(tmp_path)
    now = datetime(2026, 6, 10, 8, 0, tzinfo=timezone.utc)
    contact_client = FakeContactClient(
        {
            "example_approver_userid_a": "union-ok",
            "example_approver_userid_b": "union-fail",
        }
    )
    todo_client = FakeWorkTodoClient(fail_union_id="union-fail")

    result = create_private_approval_todo(
        {},
        context={
            "now": now,
            "contact_client": contact_client,
            "todo_client": todo_client,
            "enterprise_access_token_getter": FakeEnterpriseAccessTokenGetter(
                token="enterprise-secret-token"
            ),
        },
        settings=settings,
    )

    assert result.ok is False
    assert result.error_code == "TODO_PARTIAL_FAILED"
    assert result.data["created"][0]["task_id"] == "task-1"
    assert result.data["failed"][0]["user_id"] == "example_approver_userid_b"
    rendered = str(result.model_dump())
    assert "enterprise-secret-token" not in rendered


def test_approval_todo_tool_returns_error_when_targets_missing(tmp_path):
    settings = _settings(tmp_path)
    settings.approval_todo_target_user_ids = ""

    result = create_private_approval_todo({}, context={}, settings=settings)

    assert result.ok is False
    assert result.error_code == "TODO_TARGETS_MISSING"
    assert result.message == "无法创建工作待办：未配置目标用户。"
