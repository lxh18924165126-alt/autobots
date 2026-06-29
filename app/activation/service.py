from collections.abc import Callable, Mapping
from datetime import datetime, time, timedelta, timezone
from secrets import token_hex
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.activation.client import ActivationBackendClient, ActivationBackendError
from app.activation.extractor import (
    ActivationApplicationExtraction,
    ActivationApplicationExtractor,
    ActivationExtractionError,
)
from app.activation.schemas import ApprovalResultPayload
from app.core.config import Settings
from app.dingtalk.contact import DingTalkContactClient
from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.todo import DingTalkWorkTodoClient
from app.dingtalk.token import DingTalkAccessTokenClient
from app.llm.ollama_client import OllamaClient
from app.storage.db import get_engine, init_database
from app.storage.models import SessionRecord
from app.storage.repositories import ActivationCodeRequestRepository, SessionRepository
from app.tools.schemas import ActionDirective, ToolResult

TOOL_NAME = "apply_activation_code"
SHANGHAI_TZ = timezone(timedelta(hours=8), "Asia/Shanghai")
MAX_QUANTITY = 20


class ActivationCodeApplicationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def apply(self, args: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        open_conversation_id = str(context.get("open_conversation_id") or "").strip()

        project_name = _string_arg(args, "project_name", "project", "plugin", "plugin_name")
        reason = _string_arg(args, "reason", "apply_reason", "purpose")
        quantity_value: Any = args.get("quantity")

        activation_client = context.get("activation_client") or build_activation_backend_client(
            self.settings
        )
        try:
            allowed_projects = _allowed_projects(activation_client.list_projects())
        except ActivationBackendError as exc:
            return ToolResult(
                ok=False,
                tool_name=TOOL_NAME,
                message="无法创建激活码审批：获取项目列表失败。",
                error_code="ACTIVATION_PROJECTS_FETCH_FAILED",
                data={"details": exc.details},
            )
        extraction_result = _extract_application_from_context(
            context=context,
            settings=self.settings,
            allowed_projects=allowed_projects,
            project_name=project_name,
            reason=reason,
            quantity_value=quantity_value,
        )
        if isinstance(extraction_result, ToolResult):
            return extraction_result
        if extraction_result is not None:
            if extraction_result.project_name:
                project_name = extraction_result.project_name.strip()
            if extraction_result.reason:
                reason = extraction_result.reason.strip()
            if extraction_result.quantity is not None:
                quantity_value = extraction_result.quantity

        if not reason:
            return ToolResult(
                ok=False,
                tool_name=TOOL_NAME,
                message="无法创建激活码审批：申请理由不能为空。",
                error_code="ACTIVATION_REASON_REQUIRED",
            )
        quantity_result = _parse_quantity(quantity_value)
        if isinstance(quantity_result, ToolResult):
            return quantity_result
        quantity = quantity_result
        if not project_name or project_name not in allowed_projects:
            return ToolResult(
                ok=False,
                tool_name=TOOL_NAME,
                message="无法创建激活码审批：项目必须从激活码系统项目列表中选择，且不能选择“全部”。",
                error_code="ACTIVATION_PROJECT_INVALID",
                data={"allowed_projects": allowed_projects},
            )

        now = _context_now(context)
        due_time = _approval_due_time(now)
        request_no = _request_no(now)
        msg_id = _optional_string(context.get("msg_id"))
        payload = _approval_payload(
            request_no=request_no,
            args_context=context,
            project_name=project_name,
            reason=reason,
            quantity=quantity,
            applied_at=now,
            due_time=due_time,
            settings=self.settings,
        )
        init_database(self.settings)
        engine = get_engine(self.settings.database_url)
        with ActivationCodeRequestRepository.session_scope(engine) as session:
            repository = ActivationCodeRequestRepository(session)
            if msg_id:
                existing = repository.get_by_msg_id(msg_id)
                if existing is not None:
                    return ToolResult(
                        ok=True,
                        tool_name=TOOL_NAME,
                        message=_approval_received_message(self.settings),
                        data={
                            "request_no": existing.request_no,
                            "project_name": existing.project_name,
                            "quantity": existing.quantity,
                            "due_time": existing.due_time.isoformat(),
                            "external_request_id": existing.external_request_id,
                            "approval_url_redacted": existing.approval_url_redacted,
                            "duplicate": True,
                        },
                    )
            repository.create_request(
                request_no=request_no,
                msg_id=msg_id,
                conversation_id=_optional_string(context.get("conversation_id")) or "",
                open_conversation_id=open_conversation_id,
                sender_staff_id=_optional_string(
                    context.get("sender_staff_id") or context.get("user_id")
                ),
                sender_nick=_optional_string(context.get("sender_nick")),
                project_name=project_name,
                reason=reason,
                quantity=quantity,
                applied_at=now,
                due_time=due_time,
                external_request_id=None,
                approval_url_redacted=None,
                todo_tasks=[],
            )
        try:
            approval_response = activation_client.create_approval_request(payload)
        except ActivationBackendError as exc:
            with ActivationCodeRequestRepository.session_scope(engine) as session:
                ActivationCodeRequestRepository(session).mark_notification_failed(
                    request_no,
                    error_message=f"activation_backend_error:{exc.message}",
                )
            return ToolResult(
                ok=False,
                tool_name=TOOL_NAME,
                message="无法创建激活码审批：激活码系统审批请求失败。",
                error_code="ACTIVATION_APPROVAL_CREATE_FAILED",
                data={"details": exc.details},
            )

        approval_url = _optional_string(approval_response.get("approval_url"))
        approval_url_redacted = _redact_approval_url(approval_url)
        external_request_id = _optional_string(
            approval_response.get("external_request_id") or approval_response.get("request_id")
        )
        with ActivationCodeRequestRepository.session_scope(engine) as session:
            ActivationCodeRequestRepository(session).update_approval_metadata(
                request_no,
                external_request_id=external_request_id,
                approval_url_redacted=approval_url_redacted,
            )
        todo_tasks = self._create_approval_todos(
            context=context,
            project_name=project_name,
            reason=reason,
            quantity=quantity,
            request_no=request_no,
            due_time=due_time,
            approval_url=approval_url,
            approval_url_redacted=approval_url_redacted,
        )
        if isinstance(todo_tasks, ToolResult):
            with ActivationCodeRequestRepository.session_scope(engine) as session:
                ActivationCodeRequestRepository(session).mark_notification_failed(
                    request_no,
                    error_message=todo_tasks.error_code or "activation_todo_create_failed",
                )
            return todo_tasks

        with ActivationCodeRequestRepository.session_scope(engine) as session:
            ActivationCodeRequestRepository(session).update_todo_tasks(
                request_no=request_no,
                todo_tasks=todo_tasks,
            )

        return ToolResult(
            ok=True,
            tool_name=TOOL_NAME,
            message=_approval_received_message(self.settings),
            data={
                "request_no": request_no,
                "project_name": project_name,
                "quantity": quantity,
                "due_time": due_time.isoformat(),
                "external_request_id": external_request_id,
                "approval_url_redacted": approval_url_redacted,
                "todo_tasks": todo_tasks,
            },
            suggested_actions=_approval_received_actions(
                context=context,
                settings=self.settings,
                project_name=project_name,
                quantity=quantity,
            ),
        )

    def _create_approval_todos(
        self,
        *,
        context: dict[str, Any],
        project_name: str,
        reason: str,
        quantity: int,
        request_no: str,
        due_time: datetime,
        approval_url: str | None,
        approval_url_redacted: str | None,
    ) -> list[dict[str, object]] | ToolResult:
        enterprise_access_token_getter = context.get(
            "enterprise_access_token_getter"
        ) or _build_enterprise_access_token_getter(self.settings)
        contact_client = context.get("contact_client") or DingTalkContactClient(
            enterprise_access_token_getter=enterprise_access_token_getter
        )
        todo_client = context.get("todo_client") or DingTalkWorkTodoClient()
        due_time_ms = int(due_time.timestamp() * 1000)
        detail_url = approval_url or _fallback_detail_url(self.settings, request_no)
        created: list[dict[str, object]] = []
        failed: list[dict[str, object]] = []
        for target in _approval_targets(self.settings):
            user_id = target["user_id"]
            try:
                target_user = contact_client.get_user_by_user_id(user_id)
                if not target_user.union_id:
                    raise DingTalkApiError(
                        code="DINGTALK_CONTACT_PAYLOAD_ERROR",
                        message="钉钉用户详情响应缺少 unionId",
                    )
                source_id = _todo_source_id(request_no=request_no, user_id=user_id)
                task = todo_client.create_work_task(
                    access_token=enterprise_access_token_getter(),
                    creator_union_id=target_user.union_id,
                    executor_union_ids=[target_user.union_id],
                    subject=f"激活码申请审批：{project_name}",
                    description=(
                        f"申请人：{_optional_string(context.get('sender_nick')) or user_id}\n"
                        f"项目：{project_name}\n数量：{quantity}\n理由：{reason}"
                    ),
                    due_time_ms=due_time_ms,
                    detail_url=detail_url,
                    source_id=source_id,
                )
            except DingTalkApiError as exc:
                failed.append(
                    {
                        "user_id": user_id,
                        "display_name": target["display_name"],
                        "error_code": exc.code,
                    }
                )
                continue
            created.append(
                {
                    "user_id": user_id,
                    "display_name": target["display_name"],
                    "union_id": target_user.union_id,
                    "task_id": task.task_id,
                    "request_id": task.request_id,
                    "source_id": source_id,
                    "detail_url_redacted": approval_url_redacted,
                }
            )
        if failed:
            return ToolResult(
                ok=False,
                tool_name=TOOL_NAME,
                message=f"激活码审批待办创建失败：成功 {len(created)} 个，失败 {len(failed)} 个。",
                error_code="ACTIVATION_TODO_CREATE_FAILED",
                data={"created": created, "failed": failed},
            )
        return created


class ActivationApprovalResultService:
    def __init__(
        self,
        settings: Settings,
        *,
        todo_client: DingTalkWorkTodoClient | None = None,
        enterprise_access_token_getter: Callable[[], str] | None = None,
    ) -> None:
        self.settings = settings
        self.todo_client = todo_client
        self.enterprise_access_token_getter = enterprise_access_token_getter

    def handle(
        self,
        payload: Mapping[str, Any],
        action_executor: Any,
    ) -> tuple[int, dict[str, Any]]:
        result = ApprovalResultPayload.model_validate(payload)
        init_database(self.settings)
        engine = get_engine(self.settings.database_url)
        with ActivationCodeRequestRepository.session_scope(engine) as session:
            repository = ActivationCodeRequestRepository(session)
            stored = repository.get_by_request_no(result.request_no)
            if stored is None:
                return 404, {"ok": False, "reason": "request_not_found"}
            session_record = SessionRepository(session).get_session(
                stored.conversation_id,
                stored.sender_staff_id,
            )
            record_snapshot = {
                "request_no": stored.request_no,
                "conversation_id": stored.conversation_id,
                "open_conversation_id": stored.open_conversation_id,
                "sender_staff_id": stored.sender_staff_id,
                "sender_nick": stored.sender_nick,
                "project_name": stored.project_name,
                "quantity": stored.quantity,
                "status": stored.status,
                "notification_status": stored.notification_status,
                "todo_tasks": list(stored.todo_tasks_json or []),
                "session_webhook": _active_session_webhook(session_record),
            }
            if stored.status in {"APPROVED", "REJECTED"} and stored.notification_status == "SENT":
                self._complete_approval_todos(
                    request_no=result.request_no,
                    todo_tasks=record_snapshot["todo_tasks"],
                    engine=engine,
                )
                return 200, {"ok": True, "duplicate": True, "request_no": result.request_no}

        summary = _safe_result_summary(result)
        action_state = {
            "thread_id": f"activation:{result.request_no}",
            "conversation_id": record_snapshot["conversation_id"],
            "open_conversation_id": record_snapshot["open_conversation_id"],
            "user_id": record_snapshot["sender_staff_id"],
            "session_webhook": record_snapshot["session_webhook"],
        }
        if result.normalized_status == "APPROVED":
            private_already_sent = (
                record_snapshot["status"] == "APPROVED"
                and record_snapshot["notification_status"] in {"PRIVATE_SENT", "SENT"}
            )
            if not private_already_sent:
                try:
                    action_executor.execute(
                        [_approval_private_action(result, record_snapshot)],
                        action_state,
                    )
                except Exception as exc:
                    with ActivationCodeRequestRepository.session_scope(engine) as session:
                        ActivationCodeRequestRepository(session).mark_approved(
                            result.request_no,
                            notification_status="FAILED",
                            result_summary=summary,
                        )
                        ActivationCodeRequestRepository(session).mark_notification_error(
                            result.request_no,
                            error_message=str(exc),
                        )
                    return 500, {"ok": False, "reason": "private_notification_failed"}
                with ActivationCodeRequestRepository.session_scope(engine) as session:
                    ActivationCodeRequestRepository(session).mark_approved(
                        result.request_no,
                        notification_status="PRIVATE_SENT",
                        result_summary=summary,
                    )
            if record_snapshot["open_conversation_id"]:
                try:
                    action_executor.execute(
                        [_approval_group_action(result, record_snapshot)],
                        action_state,
                    )
                except Exception as exc:
                    with ActivationCodeRequestRepository.session_scope(engine) as session:
                        ActivationCodeRequestRepository(session).mark_notification_error(
                            result.request_no,
                            error_message=str(exc),
                        )
                    return 500, {"ok": False, "reason": "group_notification_failed"}
                with ActivationCodeRequestRepository.session_scope(engine) as session:
                    ActivationCodeRequestRepository(session).mark_approved(
                        result.request_no,
                        notification_status="SENT",
                        result_summary=summary,
                    )
            else:
                with ActivationCodeRequestRepository.session_scope(engine) as session:
                    ActivationCodeRequestRepository(session).mark_approved(
                        result.request_no,
                        notification_status="SENT",
                        result_summary=summary,
                    )
            self._complete_approval_todos(
                request_no=result.request_no,
                todo_tasks=record_snapshot["todo_tasks"],
                engine=engine,
            )
        else:
            try:
                action_executor.execute(
                    _approval_result_actions(result, record_snapshot),
                    action_state,
                )
            except Exception as exc:
                with ActivationCodeRequestRepository.session_scope(engine) as session:
                    ActivationCodeRequestRepository(session).mark_rejected(
                        result.request_no,
                        notification_status="FAILED",
                        reject_reason=result.reject_reason or "未提供拒绝理由",
                        result_summary=summary,
                    )
                    ActivationCodeRequestRepository(session).mark_notification_error(
                        result.request_no,
                        error_message=str(exc),
                    )
                return 500, {"ok": False, "reason": "notification_failed"}
            with ActivationCodeRequestRepository.session_scope(engine) as session:
                ActivationCodeRequestRepository(session).mark_rejected(
                    result.request_no,
                    notification_status="SENT",
                    reject_reason=result.reject_reason or "未提供拒绝理由",
                    result_summary=summary,
                )
            self._complete_approval_todos(
                request_no=result.request_no,
                todo_tasks=record_snapshot["todo_tasks"],
                engine=engine,
            )
        return 200, {"ok": True, "request_no": result.request_no}

    def _complete_approval_todos(
        self,
        *,
        request_no: str,
        todo_tasks: list[dict[str, object]],
        engine: Any,
    ) -> None:
        if not todo_tasks:
            return
        todo_client = self.todo_client or DingTalkWorkTodoClient()
        access_token_getter = self.enterprise_access_token_getter or (
            _build_enterprise_access_token_getter(self.settings)
        )
        completed_at = datetime.now(timezone.utc).isoformat()
        updated_tasks: list[dict[str, object]] = []
        changed = False
        for raw_task in todo_tasks:
            task = dict(raw_task)
            if task.get("completed") is True and task.get("completed_status") == "DONE":
                updated_tasks.append(task)
                continue
            union_id = _optional_string(task.get("union_id"))
            task_id = _optional_string(task.get("task_id"))
            if not union_id or not task_id:
                task["completed"] = False
                task["completed_status"] = "SKIPPED"
                task["completion_error"] = "missing_union_id_or_task_id"
                updated_tasks.append(task)
                changed = True
                continue
            try:
                todo_client.complete_work_task(
                    access_token=access_token_getter(),
                    union_id=union_id,
                    task_id=task_id,
                )
            except DingTalkApiError as exc:
                task["completed"] = False
                task["completed_status"] = "FAILED"
                task["completion_error"] = exc.code
            except Exception as exc:
                task["completed"] = False
                task["completed_status"] = "FAILED"
                task["completion_error"] = type(exc).__name__
            else:
                task["completed"] = True
                task["completed_status"] = "DONE"
                task["completed_at"] = completed_at
                task.pop("completion_error", None)
            updated_tasks.append(task)
            changed = True
        if changed:
            with ActivationCodeRequestRepository.session_scope(engine) as session:
                ActivationCodeRequestRepository(session).update_todo_tasks(
                    request_no=request_no,
                    todo_tasks=updated_tasks,
                    clear_error=False,
                )


def build_activation_backend_client(settings: Settings) -> ActivationBackendClient:
    return ActivationBackendClient(
        base_url=settings.activation_backend_base_url,
        key_id=settings.activation_backend_hmac_key_id,
        secret=settings.activation_backend_hmac_secret,
    )


def build_activation_application_extractor(settings: Settings) -> ActivationApplicationExtractor:
    return ActivationApplicationExtractor(
        OllamaClient(
            base_url=settings.ollama_base_url,
            model=settings.ollama_model,
            fallback_model=settings.ollama_fallback_model,
            timeout_seconds=settings.ollama_timeout_seconds,
            temperature=settings.ollama_temperature,
        )
    )


def _extract_application_from_context(
    *,
    context: dict[str, Any],
    settings: Settings,
    allowed_projects: list[str],
    project_name: str,
    reason: str,
    quantity_value: Any,
) -> ActivationApplicationExtraction | ToolResult | None:
    message_text = _optional_string(context.get("message_text") or context.get("raw_text"))
    if not message_text:
        return None
    extractor = context.get("activation_extractor") or build_activation_application_extractor(
        settings
    )
    applicant = (
        _optional_string(context.get("sender_nick"))
        or _optional_string(context.get("sender_staff_id") or context.get("user_id"))
        or ""
    )
    try:
        return extractor.extract(
            text=message_text,
            applicant=applicant,
            allowed_projects=allowed_projects,
            hints={
                "project_name": project_name or None,
                "reason": reason or None,
                "quantity": quantity_value,
            },
        )
    except ActivationExtractionError as exc:
        if project_name and reason:
            return None
        return ToolResult(
            ok=False,
            tool_name=TOOL_NAME,
            message="无法识别激活码申请信息，请补充项目名称、申请理由和申请数量。",
            error_code="ACTIVATION_EXTRACTION_FAILED",
            data={"details": exc.details},
        )


def _approval_payload(
    *,
    request_no: str,
    args_context: dict[str, Any],
    project_name: str,
    reason: str,
    quantity: int,
    applied_at: datetime,
    due_time: datetime,
    settings: Settings,
) -> dict[str, Any]:
    return {
        "request_no": request_no,
        "requester": _optional_string(args_context.get("sender_nick"))
        or _optional_string(args_context.get("sender_staff_id") or args_context.get("user_id"))
        or "",
        "msg_id": _optional_string(args_context.get("msg_id")),
        "conversation_id": _optional_string(args_context.get("conversation_id")),
        "open_conversation_id": _optional_string(args_context.get("open_conversation_id")),
        "sender_staff_id": _optional_string(
            args_context.get("sender_staff_id") or args_context.get("user_id")
        ),
        "sender_nick": _optional_string(args_context.get("sender_nick")),
        "project": project_name,
        "project_name": project_name,
        "reason": reason,
        "count": quantity,
        "quantity": quantity,
        "valid_days": settings.activation_default_valid_days,
        "applied_at": applied_at.isoformat(),
        "due_time": due_time.isoformat(),
        "callback_url": _activation_result_callback_url(settings),
    }


def _approval_result_actions(
    result: ApprovalResultPayload,
    record: dict[str, Any],
) -> list[ActionDirective]:
    if result.normalized_status == "APPROVED":
        actions = [_approval_private_action(result, record)]
        if record.get("open_conversation_id"):
            actions.append(_approval_group_action(result, record))
        return actions
    request_no = str(record["request_no"])
    project_name = str(record["project_name"])
    reason = result.reject_reason or "未提供拒绝理由"
    if not record.get("open_conversation_id"):
        return [
            ActionDirective(
                action="PRIVATE_REPLY",
                message_type="text",
                target_user_id=str(record["sender_staff_id"] or ""),
                content=f"你的激活码申请 {request_no}（{project_name}）已被拒绝：{reason}",
            )
        ]
    return [
        ActionDirective(
            action="GROUP_PUSH",
            message_type="text",
            target_conversation_id=str(record["open_conversation_id"]),
            content=f"激活码申请 {request_no}（{project_name}）已被拒绝：{reason}",
        )
    ]


def _approval_private_action(
    result: ApprovalResultPayload,
    record: dict[str, Any],
) -> ActionDirective:
    return ActionDirective(
        action="PRIVATE_REPLY",
        message_type="text",
        target_user_id=str(record["sender_staff_id"] or ""),
        content=_private_codes_message(result, record),
    )


def _approval_group_action(
    result: ApprovalResultPayload,
    record: dict[str, Any],
) -> ActionDirective:
    request_no = str(record["request_no"])
    project_name = str(record["project_name"])
    applicant_user_id = str(record.get("sender_staff_id") or "")
    at_user_ids = [applicant_user_id] if applicant_user_id else []
    if record.get("session_webhook"):
        return ActionDirective(
            action="SESSION_REPLY",
            message_type="text",
            content=f"激活码申请 {request_no}（{project_name}）已审批通过，已私聊发放给申请人。",
            at_user_ids=at_user_ids,
        )
    return ActionDirective(
        action="GROUP_PUSH",
        message_type="text",
        target_conversation_id=str(record["open_conversation_id"]),
        content=f"激活码申请 {request_no}（{project_name}）已审批通过，已私聊发放给申请人。",
        at_user_ids=at_user_ids,
    )


def _private_codes_message(result: ApprovalResultPayload, record: dict[str, Any]) -> str:
    codes = "\n".join(
        f"{index}. {code}" for index, code in enumerate(result.activation_codes, start=1)
    )
    if not codes:
        codes = "激活码系统未返回激活码，请联系审批人确认。"
    return (
        f"你的激活码申请 {record['request_no']} 已审批通过。\n"
        f"项目：{record['project_name']}\n"
        f"数量：{record['quantity']}\n"
        f"激活码：\n{codes}"
    )


def _safe_result_summary(result: ApprovalResultPayload) -> dict[str, object]:
    return {
        "status": result.normalized_status,
        "code_count": len(result.activation_codes),
        "external_request_id": result.external_request_id,
        "result_summary": result.result_summary,
        "reject_reason": result.reject_reason,
    }


def _active_session_webhook(session_record: SessionRecord | None) -> str | None:
    if session_record is None:
        return None
    session_webhook = _optional_string(session_record.session_webhook_encrypted_or_raw_dev)
    expires_at = session_record.session_webhook_expired_time
    if not session_webhook or expires_at is None:
        return None
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    else:
        expires_at = expires_at.astimezone(timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        return None
    return session_webhook


def _parse_quantity(value: Any) -> int | ToolResult:
    if value in (None, ""):
        return 1
    try:
        quantity = int(value)
    except (TypeError, ValueError):
        return ToolResult(
            ok=False,
            tool_name=TOOL_NAME,
            message="无法创建激活码审批：数量必须是 1 到 20 的整数。",
            error_code="ACTIVATION_QUANTITY_INVALID",
        )
    if quantity < 1 or quantity > MAX_QUANTITY:
        return ToolResult(
            ok=False,
            tool_name=TOOL_NAME,
            message="无法创建激活码审批：数量必须是 1 到 20 的整数。",
            error_code="ACTIVATION_QUANTITY_INVALID",
        )
    return quantity


def _allowed_projects(projects: list[str]) -> list[str]:
    return [
        project.strip()
        for project in projects
        if project.strip() and project.strip() != "全部"
    ]


def _approval_due_time(now: datetime) -> datetime:
    local_now = _aware_shanghai(now)
    today_18 = datetime.combine(local_now.date(), time(18, 0), tzinfo=SHANGHAI_TZ)
    if local_now < today_18:
        return today_18
    return today_18 + timedelta(days=1)


def _context_now(context: dict[str, Any]) -> datetime:
    value = context.get("now")
    if isinstance(value, datetime):
        return _aware_shanghai(value)
    return datetime.now(SHANGHAI_TZ)


def _aware_shanghai(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=SHANGHAI_TZ)
    return value.astimezone(SHANGHAI_TZ)


def _request_no(now: datetime) -> str:
    return f"AC{now.strftime('%Y%m%d%H%M%S')}{token_hex(4).upper()}"


def _todo_source_id(*, request_no: str, user_id: str) -> str:
    safe_user_id = "".join(
        char if char.isalnum() or char in {"-", "_"} else "-" for char in user_id
    )
    return f"activation-approval-{request_no}-{safe_user_id}"


def _fallback_detail_url(settings: Settings, request_no: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/activation-code/approval/{request_no}"


def _activation_result_callback_url(settings: Settings) -> str:
    configured = _optional_string(settings.activation_result_callback_url)
    if configured:
        return configured
    return f"{settings.public_base_url.rstrip('/')}/activation-code/approval-result"


def _build_enterprise_access_token_getter(settings: Settings) -> Callable[[], str]:
    token_client = DingTalkAccessTokenClient(
        app_key=settings.dingtalk_app_key,
        app_secret=settings.dingtalk_app_secret,
        refresh_skew_seconds=settings.dingtalk_access_token_refresh_skew_seconds,
    )
    return token_client.get_access_token


def _approval_targets(settings: Settings) -> list[dict[str, str]]:
    user_ids = [
        item.strip()
        for item in settings.activation_approval_user_ids.split(",")
        if item.strip()
    ]
    display_names = [
        item.strip()
        for item in settings.activation_approval_display_names.split(",")
        if item.strip()
    ]
    return [
        {
            "user_id": user_id,
            "display_name": display_names[index] if index < len(display_names) else user_id,
        }
        for index, user_id in enumerate(user_ids)
    ]


def _approval_display_names(settings: Settings) -> list[str]:
    targets = _approval_targets(settings)
    return [target["display_name"] for target in targets] or ["审批人"]


def _primary_approval_target(settings: Settings) -> dict[str, str]:
    targets = _approval_targets(settings)
    if targets:
        return targets[0]
    return {"user_id": "", "display_name": "审批人"}


def _approval_received_message(settings: Settings) -> str:
    return f"已收到激活码申请，已通知{_primary_approval_target(settings)['display_name']}审批。"


def _approval_received_actions(
    *,
    context: dict[str, Any],
    settings: Settings,
    project_name: str,
    quantity: int,
) -> list[ActionDirective]:
    if str(context.get("conversation_type") or "").strip() != "2":
        return []
    message = _approval_received_message(settings)
    primary_target = _primary_approval_target(settings)
    actions = [
        ActionDirective(
            action="SESSION_REPLY",
            message_type="text",
            content=message,
            at_user_ids=[primary_target["user_id"]] if primary_target["user_id"] else [],
        )
    ]
    applicant = (
        _optional_string(context.get("sender_nick"))
        or _optional_string(context.get("sender_staff_id") or context.get("user_id"))
        or "申请人"
    )
    for target in _approval_targets_not_confirmed_in_group(context, settings):
        actions.append(
            ActionDirective(
                action="PRIVATE_REPLY",
                message_type="text",
                target_user_id=target["user_id"],
                content=(
                    f"收到激活码审批待办：申请人{applicant}，"
                    f"项目{project_name}，数量{quantity}，请及时审批。"
                ),
            )
        )
    return actions


def _approval_targets_not_confirmed_in_group(
    context: dict[str, Any],
    settings: Settings,
) -> list[dict[str, str]]:
    member_user_ids = _configured_group_member_user_ids(context)
    if member_user_ids is None:
        return _approval_targets(settings)
    return [
        target
        for target in _approval_targets(settings)
        if target["user_id"] not in member_user_ids
    ]


def _configured_group_member_user_ids(context: dict[str, Any]) -> set[str] | None:
    group_settings = context.get("group_settings")
    if not isinstance(group_settings, dict):
        return None
    raw_members = (
        group_settings.get("member_user_ids")
        or group_settings.get("members")
        or group_settings.get("member_ids")
    )
    if raw_members is None:
        return None
    if isinstance(raw_members, str):
        candidates = raw_members.split(",")
    elif isinstance(raw_members, (list, tuple, set)):
        candidates = raw_members
    else:
        return None
    return {str(item).strip() for item in candidates if str(item).strip()}


def _string_arg(args: dict[str, Any], *names: str) -> str:
    for name in names:
        value = args.get(name)
        if value is not None:
            return str(value).strip()
    return ""


def _optional_string(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _redact_approval_url(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlsplit(url)
    safe_query: list[tuple[str, str]] = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        normalized = key.lower()
        if any(part in normalized for part in ("token", "secret", "signature", "key")):
            safe_query.append((key, "***"))
        else:
            safe_query.append((key, value))
    return urlunsplit(
        (
            parsed.scheme,
            parsed.netloc,
            parsed.path,
            urlencode(safe_query, doseq=True),
            parsed.fragment,
        )
    )
