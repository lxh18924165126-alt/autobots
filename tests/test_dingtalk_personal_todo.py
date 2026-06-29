import json

import httpx
import pytest

from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.todo import DingTalkPersonalTodoClient, DingTalkWorkTodoClient


def test_work_todo_client_creates_task_with_detail_url_and_operator():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"id": "work-task-1", "createdTime": 1781165100000, "requestId": "req-1"},
        )

    client = DingTalkWorkTodoClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    result = client.create_work_task(
        access_token="enterprise-access-1",
        creator_union_id="union-creator",
        executor_union_ids=["union-executor"],
        subject="私聊审批测试",
        description="私聊审批测试",
        due_time_ms=1781165100000,
        detail_url="https://bot.example.com/dingtalk/todo/work-detail/source-1",
        source_id="source-1",
    )

    assert captured["url"] == (
        "https://api.dingtalk.com/v1.0/todo/users/union-creator/tasks"
        "?operatorId=union-creator"
    )
    assert captured["headers"]["x-acs-dingtalk-access-token"] == "enterprise-access-1"
    assert captured["payload"] == {
        "sourceId": "source-1",
        "subject": "私聊审批测试",
        "creatorId": "union-creator",
        "description": "私聊审批测试",
        "dueTime": 1781165100000,
        "executorIds": ["union-executor"],
        "participantIds": [],
        "detailUrl": {
            "appUrl": "https://bot.example.com/dingtalk/todo/work-detail/source-1",
            "pcUrl": "https://bot.example.com/dingtalk/todo/work-detail/source-1",
        },
        "isOnlyShowExecutor": True,
    }
    assert result.task_id == "work-task-1"
    assert result.request_id == "req-1"


def test_work_todo_client_completes_task_with_done_flag():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(200, json={"result": True, "requestId": "req-complete-1"})

    client = DingTalkWorkTodoClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    result = client.complete_work_task(
        access_token="enterprise-access-1",
        union_id="union-approver",
        task_id="todo-task-1",
    )

    assert result is True
    assert captured["method"] == "PUT"
    assert captured["url"] == (
        "https://api.dingtalk.com/v1.0/todo/users/union-approver/tasks/todo-task-1"
        "?operatorId=union-approver"
    )
    assert captured["headers"]["x-acs-dingtalk-access-token"] == "enterprise-access-1"
    assert captured["payload"] == {"done": True}


def test_personal_todo_client_creates_task_without_detail_url():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["headers"] = dict(request.headers)
        captured["payload"] = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"id": "task-1", "createdTime": 1781165100000, "requestId": "req-1"},
        )

    client = DingTalkPersonalTodoClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    result = client.create_personal_task(
        access_token="user-access-1",
        subject="私聊审批测试",
        description="私聊审批测试",
        due_time_ms=1781165100000,
    )

    assert captured["url"] == "https://api.dingtalk.com/v1.0/todo/users/me/personalTasks"
    assert captured["headers"]["x-acs-dingtalk-access-token"] == "user-access-1"
    assert captured["payload"] == {
        "subject": "私聊审批测试",
        "description": "私聊审批测试",
        "dueTime": 1781165100000,
    }
    assert "detailUrl" not in captured["payload"]
    assert result.task_id == "task-1"
    assert result.request_id == "req-1"


def test_personal_todo_client_raises_for_http_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"code": "Forbidden", "message": "missing scope"})

    client = DingTalkPersonalTodoClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        client.create_personal_task(
            access_token="user-access-1",
            subject="私聊审批测试",
            description="私聊审批测试",
            due_time_ms=1781165100000,
        )

    assert exc_info.value.code == "DINGTALK_API_ERROR"
    assert exc_info.value.details["status_code"] == 403


def test_personal_todo_client_raises_for_business_error():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"code": "InvalidParameter", "message": "bad dueTime", "requestId": "req-2"},
        )

    client = DingTalkPersonalTodoClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        client.create_personal_task(
            access_token="user-access-1",
            subject="私聊审批测试",
            description="私聊审批测试",
            due_time_ms=1781165100000,
        )

    assert exc_info.value.code == "DINGTALK_API_BUSINESS_ERROR"
    assert exc_info.value.details["request_id"] == "req-2"


def test_personal_todo_client_raises_when_success_payload_has_no_task_id():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"requestId": "req-no-id"})

    client = DingTalkPersonalTodoClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )

    with pytest.raises(DingTalkApiError) as exc_info:
        client.create_personal_task(
            access_token="user-access-1",
            subject="私聊审批测试",
            description="私聊审批测试",
            due_time_ms=1781165100000,
        )

    assert exc_info.value.code == "DINGTALK_TODO_PAYLOAD_ERROR"
    assert exc_info.value.details["request_id"] == "req-no-id"
