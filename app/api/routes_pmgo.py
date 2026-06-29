from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request

from app.core.config import get_settings
from app.dingtalk.actions import build_dingtalk_action_executor
from app.pmgo.notification_schemas import (
    TaskAssignmentNotificationRequest,
    TaskAssignmentNotificationResponse,
    TaskAssignmentNotificationSendResult,
)
from app.tools.schemas import ActionDirective

router = APIRouter(prefix="/pmgo")


@router.post(
    "/notifications/task-assignment",
    response_model=TaskAssignmentNotificationResponse,
)
def send_task_assignment_notification(
    payload: TaskAssignmentNotificationRequest,
    request: Request,
    authorization: str | None = Header(default=None),
) -> TaskAssignmentNotificationResponse:
    settings = get_settings()
    expected = f"Bearer {settings.pmgo_notify_token}"
    if not settings.pmgo_notify_token or authorization != expected:
        raise HTTPException(status_code=401, detail="invalid pmgo notify token")

    executor = _get_action_executor(request)
    dry_run = bool(getattr(executor, "dry_run", settings.dingtalk_action_dry_run))
    content = _build_task_assignment_markdown(payload)
    results = [
        _send_private_notification(
            executor,
            recipient,
            payload=payload,
            content=content,
            dry_run=dry_run,
        )
        for recipient in payload.recipients
    ]
    succeeded = sum(1 for result in results if result.ok)
    failed = len(results) - succeeded
    return TaskAssignmentNotificationResponse(
        ok=failed == 0,
        dry_run=dry_run,
        total=len(results),
        succeeded=succeeded,
        failed=failed,
        results=results,
    )


def _get_action_executor(request: Request) -> Any:
    cached_executor = getattr(request.app.state, "pmgo_notify_action_executor", None)
    if cached_executor is not None:
        return cached_executor

    executor = build_dingtalk_action_executor(get_settings())
    request.app.state.pmgo_notify_action_executor = executor
    return executor


def _send_private_notification(
    executor: Any,
    recipient: str,
    *,
    payload: TaskAssignmentNotificationRequest,
    content: str,
    dry_run: bool,
) -> TaskAssignmentNotificationSendResult:
    action = ActionDirective(
        action="PRIVATE_REPLY",
        message_type="markdown",
        target_user_id=recipient,
        title=f"PMGO 任务分配 {payload.task_no}",
        content=content,
    )
    try:
        raw_results = executor.execute(
            [action],
            {"thread_id": f"pmgo-notify:{payload.task_no}:{recipient}"},
        )
        raw_result = raw_results[0] if raw_results else {}
    except Exception as exc:
        raw_result = {"ok": False, "message": str(exc)}

    result_ok = bool(raw_result.get("ok", raw_result.get("dry_run") is True))
    return TaskAssignmentNotificationSendResult(
        target_user_id=recipient,
        ok=result_ok,
        dry_run=bool(raw_result.get("dry_run", dry_run)),
        action=str(raw_result.get("action", "PRIVATE_REPLY")),
        code=raw_result.get("code"),
        message=raw_result.get("message"),
        details=raw_result.get("details") or {},
    )


def _build_task_assignment_markdown(payload: TaskAssignmentNotificationRequest) -> str:
    task_url = str(payload.task_url)
    return "\n".join(
        [
            "### PMGO 任务分配通知",
            "",
            f"- 任务编号：{payload.task_no}",
            f"- 标题：{payload.title}",
            f"- 项目：{payload.project_name}",
            f"- 创建人：{payload.creator_name}",
            f"- 任务链接：[查看任务]({task_url})",
        ]
    )
