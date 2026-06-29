from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import Settings
from app.dingtalk.contact import DingTalkContactClient
from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.todo import DingTalkWorkTodoClient
from app.dingtalk.token import DingTalkAccessTokenClient
from app.tools.schemas import ToolResult

TOOL_NAME = "create_private_approval_todo"


def create_private_approval_todo(
    args: dict[str, Any],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    del args
    now = _context_now(context)
    target_user_ids = _target_user_ids(settings, context)
    if not target_user_ids:
        return ToolResult(
            ok=False,
            tool_name=TOOL_NAME,
            message="无法创建工作待办：未配置目标用户。",
            error_code="TODO_TARGETS_MISSING",
        )

    enterprise_access_token_getter = context.get(
        "enterprise_access_token_getter"
    ) or _build_enterprise_access_token_getter(settings)
    contact_client = context.get("contact_client") or DingTalkContactClient(
        enterprise_access_token_getter=enterprise_access_token_getter
    )
    todo_client = context.get("todo_client") or DingTalkWorkTodoClient()
    due_time_ms = int((now + timedelta(days=settings.approval_todo_due_days)).timestamp() * 1000)
    created: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []

    for user_id in target_user_ids:
        try:
            target_user = contact_client.get_user_by_user_id(user_id)
            if not target_user.union_id:
                raise DingTalkApiError(
                    code="DINGTALK_CONTACT_PAYLOAD_ERROR",
                    message="钉钉用户详情响应缺少 unionId",
                )
            union_id = target_user.union_id
            source_id = _work_todo_source_id(user_id=user_id, now=now)
            detail_url = _work_todo_detail_url(settings, source_id)
            task = todo_client.create_work_task(
                access_token=enterprise_access_token_getter(),
                creator_union_id=union_id,
                executor_union_ids=[union_id],
                subject=settings.approval_todo_subject,
                description=settings.approval_todo_subject,
                due_time_ms=due_time_ms,
                detail_url=detail_url,
                source_id=source_id,
            )
        except DingTalkApiError as exc:
            failed.append(
                {
                    "user_id": user_id,
                    "error_code": exc.code,
                    "details": _safe_error_details(getattr(exc, "details", {})),
                }
            )
            continue
        created.append(
            {
                "user_id": user_id,
                "union_id": union_id,
                "task_id": task.task_id,
                "request_id": task.request_id,
                "detail_url": detail_url,
            }
        )

    if failed:
        return ToolResult(
            ok=False,
            tool_name=TOOL_NAME,
            message=f"工作待办创建部分失败：成功 {len(created)} 个，失败 {len(failed)} 个。",
            error_code="TODO_PARTIAL_FAILED" if created else "TODO_CREATE_FAILED",
            data={"created": created, "failed": failed, "due_time_ms": due_time_ms},
        )
    return ToolResult(
        ok=True,
        tool_name=TOOL_NAME,
        message=f"已创建 {len(created)} 个工作待办：{settings.approval_todo_subject}",
        data={"created": created, "due_time_ms": due_time_ms},
    )


def _build_enterprise_access_token_getter(settings: Settings) -> Callable[[], str]:
    token_client = DingTalkAccessTokenClient(
        app_key=settings.dingtalk_app_key,
        app_secret=settings.dingtalk_app_secret,
        refresh_skew_seconds=settings.dingtalk_access_token_refresh_skew_seconds,
    )
    return token_client.get_access_token


def _context_now(context: dict[str, Any]) -> datetime:
    value = context.get("now")
    if isinstance(value, datetime):
        return _aware_utc(value)
    return datetime.now(timezone.utc)


def _target_user_ids(settings: Settings, context: dict[str, Any]) -> list[str]:
    configured_user_ids = [
        item.strip()
        for item in settings.approval_todo_target_user_ids.split(",")
        if item.strip()
    ]
    current_user_id = str(context.get("user_id") or "").strip()
    if current_user_id:
        return [current_user_id]
    return configured_user_ids


def _work_todo_source_id(*, user_id: str, now: datetime) -> str:
    return f"approval-todo-{user_id}-{int(now.timestamp() * 1000)}"


def _work_todo_detail_url(settings: Settings, source_id: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/dingtalk/auth/work-detail/{source_id}"


def _safe_error_details(details: dict[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in details.items()
        if key in {"code", "message", "request_id", "errcode", "errmsg", "status_code"}
    }


def _aware_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)
