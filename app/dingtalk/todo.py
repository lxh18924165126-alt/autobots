from dataclasses import dataclass
from urllib.parse import quote

import httpx

from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.user_auth import _raise_for_api_error

PERSONAL_TODO_URL = "https://api.dingtalk.com/v1.0/todo/users/me/personalTasks"
WORK_TODO_URL_TEMPLATE = "https://api.dingtalk.com/v1.0/todo/users/{union_id}/tasks"
WORK_TODO_TASK_URL_TEMPLATE = (
    "https://api.dingtalk.com/v1.0/todo/users/{union_id}/tasks/{task_id}"
)


@dataclass(frozen=True)
class DingTalkPersonalTodoResult:
    task_id: str
    created_time: int | None = None
    request_id: str | None = None


@dataclass(frozen=True)
class DingTalkWorkTodoResult:
    task_id: str
    created_time: int | None = None
    request_id: str | None = None


class DingTalkPersonalTodoClient:
    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self.http_client = http_client or httpx.Client(timeout=30)

    def create_personal_task(
        self,
        *,
        access_token: str,
        subject: str,
        description: str,
        due_time_ms: int,
    ) -> DingTalkPersonalTodoResult:
        response = self.http_client.post(
            PERSONAL_TODO_URL,
            headers={
                "x-acs-dingtalk-access-token": access_token,
                "Content-Type": "application/json",
            },
            json={
                "subject": subject,
                "description": description,
                "dueTime": due_time_ms,
            },
        )
        payload = _raise_for_api_error(response)
        task_id = payload.get("id") or payload.get("taskId")
        request_id = payload.get("requestId") or payload.get("requestid")
        if task_id is None:
            raise DingTalkApiError(
                code="DINGTALK_TODO_PAYLOAD_ERROR",
                message="钉钉待办创建响应缺少任务 ID",
                details={"request_id": request_id},
            )
        return DingTalkPersonalTodoResult(
            task_id=str(task_id),
            created_time=payload.get("createdTime"),
            request_id=request_id,
        )


class DingTalkWorkTodoClient:
    def __init__(self, *, http_client: httpx.Client | None = None) -> None:
        self.http_client = http_client or httpx.Client(timeout=30)

    def create_work_task(
        self,
        *,
        access_token: str,
        creator_union_id: str,
        executor_union_ids: list[str],
        subject: str,
        description: str,
        due_time_ms: int,
        detail_url: str,
        source_id: str,
    ) -> DingTalkWorkTodoResult:
        response = self.http_client.post(
            WORK_TODO_URL_TEMPLATE.format(union_id=quote(creator_union_id, safe="")),
            params={"operatorId": creator_union_id},
            headers={
                "x-acs-dingtalk-access-token": access_token,
                "Content-Type": "application/json",
            },
            json={
                "sourceId": source_id,
                "subject": subject,
                "creatorId": creator_union_id,
                "description": description,
                "dueTime": due_time_ms,
                "executorIds": executor_union_ids,
                "participantIds": [],
                "detailUrl": {"appUrl": detail_url, "pcUrl": detail_url},
                "isOnlyShowExecutor": True,
            },
        )
        payload = _raise_for_api_error(response)
        task_id = payload.get("id") or payload.get("taskId")
        request_id = payload.get("requestId") or payload.get("requestid")
        if task_id is None:
            raise DingTalkApiError(
                code="DINGTALK_TODO_PAYLOAD_ERROR",
                message="钉钉待办创建响应缺少任务 ID",
                details={"request_id": request_id},
            )
        return DingTalkWorkTodoResult(
            task_id=str(task_id),
            created_time=payload.get("createdTime"),
            request_id=request_id,
        )

    def complete_work_task(
        self,
        *,
        access_token: str,
        union_id: str,
        task_id: str,
    ) -> bool:
        response = self.http_client.put(
            WORK_TODO_TASK_URL_TEMPLATE.format(
                union_id=quote(union_id, safe=""),
                task_id=quote(task_id, safe=""),
            ),
            params={"operatorId": union_id},
            headers={
                "x-acs-dingtalk-access-token": access_token,
                "Content-Type": "application/json",
            },
            json={"done": True},
        )
        payload = _raise_for_api_error(response)
        result = payload.get("result", True)
        if result is False:
            raise DingTalkApiError(
                code="DINGTALK_TODO_COMPLETE_FAILED",
                message="钉钉待办完成响应为失败",
                details={"request_id": payload.get("requestId") or payload.get("requestid")},
            )
        return True
