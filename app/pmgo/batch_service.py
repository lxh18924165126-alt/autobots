import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from app.agent.confirmation import ConfirmationManager
from app.core.config import Settings
from app.llm.ollama_client import OllamaClient
from app.pmgo.batch_splitter import PmgoBatchTaskSplitter
from app.pmgo.client import PmgoBackendError
from app.pmgo.extractor import PmgoProjectExtraction, PmgoProjectExtractor
from app.pmgo.service import build_pmgo_backend_client
from app.policy.loader import PolicyLoader
from app.storage.db import get_engine, init_database
from app.storage.models import PmgoTaskBatch
from app.storage.repositories import PmgoTaskBatchRepository
from app.tools.schemas import ActionDirective, ToolResult

TOOL_NAME = "create_pmgo_task_batch"


class PmgoTaskBatchApplicationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        init_database(settings)

    def apply(self, args: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        mode = str(args.get("mode") or "preview")
        if mode == "create":
            return self._create(args, context)
        return self._preview(context)

    def _preview(self, context: dict[str, Any]) -> ToolResult:
        now = _context_now(context)
        message_text = str(context.get("message_text") or "").strip()
        if len(message_text) > self.settings.pmgo_batch_task_max_text_chars:
            return _error(
                "PMGO_BATCH_TEXT_TOO_LONG",
                (
                    "批量需求文本过长，请控制在 "
                    f"{self.settings.pmgo_batch_task_max_text_chars} 字以内或分批提交。"
                ),
            )

        msg_id = _message_id(context)
        clarification_key = _clarification_key(context)
        engine = get_engine(self.settings.database_url)
        pending_batch: PmgoTaskBatch | None = None
        with PmgoTaskBatchRepository.session_scope(engine) as session:
            repo = PmgoTaskBatchRepository(session)
            existing = repo.get_by_msg_id(msg_id)
            if existing is not None and existing.status == "WAITING_CONFIRMATION":
                return _preview_result_from_batch(existing, context)
            pending_batch = repo.get_active_pending_project(clarification_key, now=now)

        source_text = (
            pending_batch.source_message_text if pending_batch is not None else message_text
        )
        project_probe_text = (
            f"{source_text}\n{message_text}" if pending_batch is not None else message_text
        )
        projects_result = self._list_projects(context)
        if isinstance(projects_result, ToolResult):
            return projects_result
        projects = projects_result

        extractor = context.get("pmgo_extractor") or PmgoProjectExtractor()
        extraction = extractor.extract(
            message_text=project_probe_text,
            conversation_title=_conversation_title(context),
            projects=projects,
        )
        threshold = self.settings.pmgo_task_project_confidence_threshold
        use_unknown = pending_batch is not None and not _is_confident(extraction, threshold)
        if not use_unknown and not _is_confident(extraction, threshold):
            expires_at = now + timedelta(seconds=self.settings.pmgo_task_pending_ttl_seconds)
            batch_no = _new_batch_no()
            with PmgoTaskBatchRepository.session_scope(engine) as session:
                PmgoTaskBatchRepository(session).create_batch(
                    batch_no=batch_no,
                    msg_id=msg_id,
                    conversation_id=str(context.get("conversation_id") or ""),
                    conversation_type=str(context.get("conversation_type") or ""),
                    sender_staff_id=_sender_user_id(context) or None,
                    sender_nick=str(context.get("sender_nick") or "") or None,
                    source_message_text=message_text,
                    project_id=None,
                    project_name=None,
                    status="WAITING_PROJECT",
                    clarification_key=clarification_key,
                    expires_at=expires_at,
                )
            return _project_clarification_result(context)

        project_id = (
            self.settings.pmgo_task_unknown_project_id
            if use_unknown
            else extraction.project_id
        )
        project_name = _project_name(projects, project_id) or extraction.project_name
        split_items = self._split_items(source_text, context)
        if isinstance(split_items, ToolResult):
            return split_items

        batch_no = pending_batch.batch_no if pending_batch is not None else _new_batch_no()
        if pending_batch is None:
            with PmgoTaskBatchRepository.session_scope(engine) as session:
                PmgoTaskBatchRepository(session).create_batch(
                    batch_no=batch_no,
                    msg_id=msg_id,
                    conversation_id=str(context.get("conversation_id") or ""),
                    conversation_type=str(context.get("conversation_type") or ""),
                    sender_staff_id=_sender_user_id(context) or None,
                    sender_nick=str(context.get("sender_nick") or "") or None,
                    source_message_text=source_text,
                    project_id=project_id,
                    project_name=project_name,
                    status="DRAFT",
                    clarification_key=clarification_key,
                )

        confirmation_task_no = self._create_confirmation_task(
            batch_no=batch_no,
            msg_id=msg_id,
            context=context,
        )
        with PmgoTaskBatchRepository.session_scope(engine) as session:
            batch = PmgoTaskBatchRepository(session).mark_waiting_confirmation(
                batch_no,
                project_id=project_id or "",
                project_name=project_name,
                split_items=split_items,
                confirmation_task_no=confirmation_task_no,
            )
            if batch is None:
                return _error("PMGO_BATCH_NOT_FOUND", "批量任务草稿不存在，请重新发送需求。")
            return _preview_result_from_batch(batch, context, extraction, use_unknown=use_unknown)

    def _create(self, args: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        batch_no = str(args.get("batch_no") or "")
        if not batch_no:
            return _error("PMGO_BATCH_NO_MISSING", "确认任务缺少批次号，无法创建。")

        engine = get_engine(self.settings.database_url)
        with PmgoTaskBatchRepository.session_scope(engine) as session:
            batch = PmgoTaskBatchRepository(session).get_by_batch_no(batch_no)
            if batch is None:
                return _error("PMGO_BATCH_NOT_FOUND", "批量任务草稿不存在，请重新发送需求。")
            batch_snapshot = _batch_to_dict(batch)

        existing_result = batch_snapshot.get("result_json") or {}
        existing_items = _result_items_by_index(existing_result)
        split_items = batch_snapshot.get("split_items_json") or []
        if not split_items:
            return _error("PMGO_BATCH_ITEMS_MISSING", "批量任务草稿缺少拆分结果，请重新发送需求。")

        pmgo_client = context.get("pmgo_client") or build_pmgo_backend_client(self.settings)
        results: list[dict[str, Any]] = []
        success_count = 0
        failure_count = 0
        for index, item in enumerate(split_items, start=1):
            previous = existing_items.get(index)
            if previous is not None and previous.get("status") == "CREATED":
                results.append(previous)
                success_count += 1
                continue
            title = str(item.get("title") or "").strip() or f"批量任务 {index}"
            payload = self._work_item_payload(
                batch=batch_snapshot,
                context=context,
                item=item,
                index=index,
                title=title,
            )
            try:
                created = pmgo_client.create_work_item(payload)
            except PmgoBackendError as exc:
                failure_count += 1
                results.append(
                    {
                        "index": index,
                        "title": title,
                        "status": "FAILED",
                        "error": exc.message,
                        "details": exc.details,
                    }
                )
                continue
            work_item = created.get("workItem") or {}
            success_count += 1
            results.append(
                {
                    "index": index,
                    "title": title,
                    "status": "CREATED",
                    "work_item": work_item,
                    "task_url": str(created.get("taskUrl") or ""),
                    "result": created,
                }
            )

        ok = failure_count == 0
        status = "CREATED" if ok else "PARTIAL_FAILED"
        result_payload = {
            "success_count": success_count,
            "failure_count": failure_count,
            "items": results,
        }
        with PmgoTaskBatchRepository.session_scope(engine) as session:
            PmgoTaskBatchRepository(session).update_result(
                batch_no,
                status=status,
                result=result_payload,
                error_message=None if ok else "部分 PMGO 任务创建失败",
            )

        message = _creation_summary_message(success_count, failure_count, results)
        return ToolResult(
            ok=ok,
            tool_name=TOOL_NAME,
            message=message,
            data={"batch_no": batch_no, **result_payload},
            suggested_actions=[
                ActionDirective(
                    action="SESSION_REPLY",
                    message_type="markdown",
                    content=message,
                    at_user_ids=[_sender_user_id(context)] if _sender_user_id(context) else [],
                )
            ],
            error_code=None if ok else "PMGO_BATCH_PARTIAL_FAILED",
        )

    def _list_projects(self, context: dict[str, Any]) -> list[dict[str, Any]] | ToolResult:
        pmgo_client = context.get("pmgo_client") or build_pmgo_backend_client(self.settings)
        try:
            return pmgo_client.list_projects()
        except PmgoBackendError as exc:
            return _error(
                "PMGO_PROJECT_LIST_FAILED",
                "获取 PMGO 项目列表失败，请稍后重试。",
                details=exc.details,
            )

    def _split_items(
        self,
        text: str,
        context: dict[str, Any],
    ) -> list[dict[str, str]] | ToolResult:
        splitter = context.get("pmgo_batch_splitter")
        if splitter is None:
            splitter = PmgoBatchTaskSplitter(
                OllamaClient(
                    base_url=self.settings.ollama_base_url,
                    model=self.settings.ollama_model,
                    fallback_model=self.settings.ollama_fallback_model,
                    timeout_seconds=self.settings.ollama_timeout_seconds,
                    temperature=self.settings.ollama_temperature,
                )
            )
        items = splitter.split(text)
        normalized = [
            {
                "title": str(item.get("title") or "").strip()[:120],
                "description": str(item.get("description") or item.get("title") or "").strip(),
            }
            for item in items
            if str(item.get("title") or "").strip()
        ]
        if not normalized:
            return _error("PMGO_BATCH_NO_ITEMS", "没有拆分出可创建的任务，请补充需求明细。")
        if len(normalized) > self.settings.pmgo_batch_task_max_items:
            return _error(
                "PMGO_BATCH_TOO_MANY_ITEMS",
                (
                    f"本次拆分出 {len(normalized)} 条任务，超过上限 "
                    f"{self.settings.pmgo_batch_task_max_items} 条，请分批提交。"
                ),
            )
        return normalized

    def _create_confirmation_task(
        self,
        *,
        batch_no: str,
        msg_id: str,
        context: dict[str, Any],
    ) -> str:
        manager = context.get("confirmation_manager")
        if not isinstance(manager, ConfirmationManager):
            manager = ConfirmationManager(
                settings=self.settings,
                policy=PolicyLoader.from_files("config/policy.yaml", "config/groups.yaml"),
            )
        return manager.create_pending_task(
            msg_id=msg_id,
            conversation_id=str(context.get("conversation_id") or ""),
            sender_staff_id=_sender_user_id(context),
            intent="run_tool",
            tool_name=TOOL_NAME,
            tool_args={"mode": "create", "batch_no": batch_no},
            risk_level="L1",
            now=_context_now(context),
        )

    def _work_item_payload(
        self,
        *,
        batch: dict[str, Any],
        context: dict[str, Any],
        item: dict[str, Any],
        index: int,
        title: str,
    ) -> dict[str, Any]:
        payload = {
            "externalEventId": (
                f"dingtalk:{self.settings.dingtalk_corp_id or 'local'}:"
                f"{batch['batch_no']}:{index}"
            ),
            "sourceMessageId": batch["msg_id"],
            "sourceConversationId": batch["conversation_id"],
            "sourceConversationTitle": _conversation_title(context),
            "senderUserId": batch.get("sender_staff_id") or _sender_user_id(context),
            "senderNick": batch.get("sender_nick") or str(context.get("sender_nick") or ""),
            "messageText": str(item.get("description") or title),
            "title": title,
            "projectId": batch.get("project_id") or self.settings.pmgo_task_unknown_project_id,
            "inferenceConfidence": 1.0 if batch.get("project_id") else 0.0,
            "inferenceReason": "PMGO 批量任务拆分后经用户确认创建",
        }
        return payload


def _context_now(context: dict[str, Any]) -> datetime:
    value = context.get("now")
    if isinstance(value, datetime):
        return value
    return datetime.now(timezone.utc)


def _message_id(context: dict[str, Any]) -> str:
    return str(
        context.get("msg_id")
        or f"local-batch-{_sender_user_id(context)}-{context.get('conversation_id')}"
    )


def _sender_user_id(context: dict[str, Any]) -> str:
    return str(context.get("sender_staff_id") or context.get("user_id") or "")


def _clarification_key(context: dict[str, Any]) -> str:
    return f"{context.get('conversation_id') or ''}:{_sender_user_id(context)}"


def _conversation_title(context: dict[str, Any]) -> str:
    return str(
        context.get("conversation_title")
        or context.get("group_settings", {}).get("name")
        or ""
    )


def _new_batch_no() -> str:
    return f"pmgo-batch-{uuid.uuid4().hex[:12]}"


def _is_confident(extraction: PmgoProjectExtraction, threshold: float) -> bool:
    return bool(extraction.project_id) and extraction.confidence >= threshold


def _project_name(projects: list[dict[str, Any]], project_id: str | None) -> str | None:
    for project in projects:
        if str(project.get("projectId") or "") == (project_id or ""):
            return str(project.get("projectName") or "")
    return None


def _project_clarification_result(context: dict[str, Any]) -> ToolResult:
    content = "我还没识别出这批任务所属项目，请补充项目名称。"
    return ToolResult(
        ok=False,
        tool_name=TOOL_NAME,
        message=content,
        error_code="PMGO_BATCH_PROJECT_NEEDS_CLARIFICATION",
        suggested_actions=[
            ActionDirective(
                action="SESSION_REPLY",
                message_type="text",
                content=content,
                at_user_ids=[_sender_user_id(context)] if _sender_user_id(context) else [],
            )
        ],
    )


def _preview_result_from_batch(
    batch: PmgoTaskBatch,
    context: dict[str, Any],
    extraction: PmgoProjectExtraction | None = None,
    *,
    use_unknown: bool = False,
) -> ToolResult:
    items = batch.split_items_json or []
    project_name = batch.project_name or ("未知产品项目" if use_unknown else "未知")
    lines = [
        f"请确认是否创建以下 {len(items)} 条 PMGO 任务：",
        "",
        f"项目：{project_name}",
    ]
    if use_unknown:
        lines.append("说明：补充后仍未识别项目，确认后将进入未知产品项目。")
    if extraction is not None and extraction.reason:
        lines.append(f"识别依据：{extraction.reason}")
    lines.append("")
    for index, item in enumerate(items, start=1):
        lines.append(f"{index}. {item.get('title')}")
    if str(context.get("conversation_type") or "") == "2":
        confirm_text = "@机器人 确认"
        cancel_text = "@机器人 取消"
        confirm_with_task_text = f"@机器人 确认 {batch.confirmation_task_no}"
        cancel_with_task_text = f"@机器人 取消 {batch.confirmation_task_no}"
    else:
        confirm_text = "确认"
        cancel_text = "取消"
        confirm_with_task_text = f"确认 {batch.confirmation_task_no}"
        cancel_with_task_text = f"取消 {batch.confirmation_task_no}"
    lines.extend(
        [
            "",
            f"确认创建请回复：{confirm_text}",
            f"取消请回复：{cancel_text}",
            (
                "如当前有多个待确认任务，请回复："
                f"{confirm_with_task_text} / {cancel_with_task_text}"
            ),
        ]
    )
    message = "\n".join(lines)
    return ToolResult(
        ok=True,
        tool_name=TOOL_NAME,
        message=message,
        data={
            "batch_no": batch.batch_no,
            "project_id": batch.project_id,
            "confirmation_task_no": batch.confirmation_task_no,
            "items": items,
        },
        suggested_actions=[
            ActionDirective(
                action="SESSION_REPLY",
                message_type="markdown",
                content=message,
                at_user_ids=[_sender_user_id(context)] if _sender_user_id(context) else [],
            )
        ],
    )


def _batch_to_dict(batch: PmgoTaskBatch) -> dict[str, Any]:
    return {
        "batch_no": batch.batch_no,
        "msg_id": batch.msg_id,
        "conversation_id": batch.conversation_id,
        "conversation_type": batch.conversation_type,
        "sender_staff_id": batch.sender_staff_id,
        "sender_nick": batch.sender_nick,
        "source_message_text": batch.source_message_text,
        "project_id": batch.project_id,
        "project_name": batch.project_name,
        "status": batch.status,
        "split_items_json": batch.split_items_json or [],
        "result_json": batch.result_json or {},
    }


def _result_items_by_index(result: dict[str, Any]) -> dict[int, dict[str, Any]]:
    items = result.get("items") if isinstance(result, dict) else []
    mapped: dict[int, dict[str, Any]] = {}
    if not isinstance(items, list):
        return mapped
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("index"))
        except (TypeError, ValueError):
            continue
        mapped[index] = item
    return mapped


def _creation_summary_message(
    success_count: int,
    failure_count: int,
    items: list[dict[str, Any]],
) -> str:
    lines = [f"批量创建完成：成功 {success_count} 条，失败 {failure_count} 条", ""]
    created_items = [item for item in items if item.get("status") == "CREATED"]
    failed_items = [item for item in items if item.get("status") != "CREATED"]
    if created_items:
        lines.append("已创建：")
        for item in created_items:
            work_item = item.get("work_item") if isinstance(item.get("work_item"), dict) else {}
            work_item_no = str(work_item.get("workItemNo") or "")
            task_url = str(item.get("task_url") or "")
            title = str(item.get("title") or "")
            lines.append(f"{item.get('index')}. {work_item_no} {title}\n{task_url}".strip())
    if failed_items:
        lines.append("")
        lines.append("创建失败：")
        for item in failed_items:
            lines.append(f"{item.get('index')}. {item.get('title')}：{item.get('error')}")
    return "\n".join(lines).strip()


def _error(code: str, message: str, details: dict[str, Any] | None = None) -> ToolResult:
    return ToolResult(
        ok=False,
        tool_name=TOOL_NAME,
        message=message,
        error_code=code,
        data=details or {},
    )
