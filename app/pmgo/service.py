import re
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import Settings
from app.dingtalk.message_files import build_dingtalk_message_file_downloader
from app.pmgo.client import PmgoBackendClient, PmgoBackendError
from app.pmgo.extractor import PmgoProjectExtraction, PmgoProjectExtractor
from app.storage.db import get_engine, init_database
from app.storage.repositories import PmgoTaskRequestRepository
from app.tools.schemas import ActionDirective, ToolResult

TOOL_NAME = "create_pmgo_task"
TASK_INTENT_PATTERN = re.compile(
    r"(创建|记录|登记|新增|提交|提个|提一个|安排|建|加).{0,24}(任务|需求|问题|缺陷|bug|BUG|工作项)"
    r"|"
    r"(任务|需求|问题|缺陷|bug|BUG|工作项).{0,16}(创建|记录|登记|新增|提交|安排|建|加)"
)
LEADING_AT_PATTERN = re.compile(r"^\s*@\S+\s*")
PROJECT_CANDIDATE_SELECTION_PATTERN = re.compile(
    r"^\s*(?:选|选择|第)?\s*([1-3一二三])\s*(?:个|项|号|项目)?\s*$"
)


class PmgoTaskApplicationService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        init_database(settings)

    def apply(self, args: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        now = _context_now(context)
        message_text = str(context.get("message_text") or args.get("message") or "").strip()
        conversation_type = str(context.get("conversation_type") or "")
        if conversation_type == "1" and not self.settings.pmgo_task_allow_private:
            return _error("PMGO_TASK_PRIVATE_DISABLED", "当前未开启私聊创建 PMGO 任务。")

        msg_id = _message_id(context)
        clarification_key = _clarification_key(context)
        is_task_creation_intent = _is_task_creation_intent(message_text)
        engine = get_engine(self.settings.database_url)
        with PmgoTaskRequestRepository.session_scope(engine) as session:
            repo = PmgoTaskRequestRepository(session)
            existing_current = repo.get_by_msg_id(msg_id)
            if existing_current is not None and existing_current.status == "CREATED":
                return _created_result_from_record(existing_current)
            if existing_current is not None and existing_current.status == "WAITING_PROJECT":
                if _is_pending_expired(existing_current.expires_at, now):
                    existing_current.status = "EXPIRED"
                    session.flush()
                else:
                    return _project_clarification_result(
                        context,
                        _stored_project_candidates(existing_current),
                    )
            pending = repo.get_active_pending(clarification_key, now=now)
            if pending is not None and is_task_creation_intent:
                pending = None

        if pending is None and not is_task_creation_intent:
            return _error("PMGO_TASK_INTENT_LOW_CONFIDENCE", "请明确说明要创建或记录任务后再发送。")

        pmgo_client = context.get("pmgo_client") or build_pmgo_backend_client(self.settings)
        try:
            projects = pmgo_client.list_projects()
        except PmgoBackendError as exc:
            return _error(
                "PMGO_PROJECT_LIST_FAILED",
                "获取 PMGO 项目列表失败，请稍后重试。",
                details=exc.details,
            )

        extractor = context.get("pmgo_extractor") or PmgoProjectExtractor()
        conversation_title = str(
            context.get("conversation_title")
            or context.get("group_settings", {}).get("name")
            or ""
        )
        selected_project = _selected_pending_project(pending, message_text)
        if selected_project is not None:
            extraction = PmgoProjectExtraction(
                project_id=selected_project["project_id"],
                project_name=selected_project["project_name"],
                confidence=1.0,
                reason="用户从候选项目中选择",
            )
        else:
            extraction = extractor.extract(
                message_text=message_text,
                conversation_title=conversation_title,
                projects=projects,
            )
        threshold = self.settings.pmgo_task_project_confidence_threshold
        use_unknown = pending is not None and not _is_confident(extraction, threshold)
        if not use_unknown and not _is_confident(extraction, threshold):
            title = _clean_title(message_text)
            expires_at = now + timedelta(seconds=self.settings.pmgo_task_pending_ttl_seconds)
            message_attachments = _message_attachments(context)
            project_candidates = _project_candidates(extraction)
            with PmgoTaskRequestRepository.session_scope(engine) as session:
                PmgoTaskRequestRepository(session).create_request(
                    msg_id=msg_id,
                    conversation_id=str(context.get("conversation_id") or ""),
                    conversation_type=conversation_type,
                    sender_staff_id=(
                        str(context.get("sender_staff_id") or context.get("user_id") or "")
                        or None
                    ),
                    sender_nick=str(context.get("sender_nick") or "") or None,
                    source_message_text=message_text,
                    normalized_title=title,
                    project_id=None,
                    project_name=None,
                    status="WAITING_PROJECT",
                    clarification_key=clarification_key,
                    message_attachments=message_attachments,
                    project_candidates=project_candidates,
                    expires_at=expires_at,
                )
            return _project_clarification_result(context, project_candidates)

        project_id = (
            self.settings.pmgo_task_unknown_project_id
            if use_unknown
            else extraction.project_id
        )
        project_name = _project_name(projects, project_id) or extraction.project_name
        title = pending.normalized_title if pending is not None else _clean_title(message_text)
        source_text = pending.source_message_text if pending is not None else message_text
        source_message_id = pending.msg_id if pending is not None else msg_id
        external_event_id = (
            f"dingtalk:{self.settings.dingtalk_corp_id or 'local'}:{source_message_id}"
        )
        inference_reason = (
            extraction.reason
            if not use_unknown
            else f"{extraction.reason}; 追问后仍未识别，放入未知产品项目"
        )
        payload = {
            "externalEventId": external_event_id,
            "sourceMessageId": source_message_id,
            "sourceConversationId": str(context.get("conversation_id") or ""),
            "sourceConversationTitle": conversation_title,
            "senderUserId": _sender_user_id(context),
            "senderNick": str(context.get("sender_nick") or ""),
            "messageText": source_text,
            "title": title,
            "projectId": project_id,
            "inferenceConfidence": extraction.confidence,
            "inferenceReason": inference_reason,
        }
        message_created_at = None if pending is not None else _message_created_at(context)
        if message_created_at is not None:
            payload["messageCreatedAt"] = message_created_at.isoformat()
        try:
            created = pmgo_client.create_work_item(payload)
        except PmgoBackendError as exc:
            return _error(
                "PMGO_WORK_ITEM_CREATE_FAILED",
                "PMGO 任务创建失败，请稍后重试。",
                details=exc.details,
            )

        work_item = created.get("workItem") or {}
        task_url = str(created.get("taskUrl") or "")
        message_attachments = (
            pending.message_attachments_json
            if pending is not None and pending.message_attachments_json
            else _message_attachments(context)
        )
        attachment_uploads = _upload_message_attachments(
            context=context,
            settings=self.settings,
            pmgo_client=pmgo_client,
            work_item_id=str(work_item.get("workItemId") or ""),
            attachments=message_attachments,
        )
        with PmgoTaskRequestRepository.session_scope(engine) as session:
            repo = PmgoTaskRequestRepository(session)
            repo.create_request(
                msg_id=msg_id,
                conversation_id=str(context.get("conversation_id") or ""),
                conversation_type=conversation_type,
                sender_staff_id=_sender_user_id(context) or None,
                sender_nick=str(context.get("sender_nick") or "") or None,
                source_message_text=source_text,
                normalized_title=title,
                message_attachments=message_attachments,
                project_id=project_id,
                project_name=project_name,
                status="CREATED",
                clarification_key=clarification_key,
            )
            repo.mark_created(
                msg_id,
                project_id=project_id or "",
                project_name=project_name,
                pmgo_work_item_id=str(work_item.get("workItemId") or ""),
                task_url=task_url,
                result=created,
            )
            if pending is not None and pending.msg_id != msg_id:
                repo.mark_created(
                    pending.msg_id,
                    project_id=project_id or "",
                    project_name=project_name,
                    pmgo_work_item_id=str(work_item.get("workItemId") or ""),
                    task_url=task_url,
                    result=created,
                )
        message = f"任务创建成功：{work_item.get('workItemNo', '')} {title}\n{task_url}".strip()
        if attachment_uploads["failed_count"]:
            message = f"{message}\n图片附件上传失败，请稍后手动补充或重试。"
        data = {"work_item": work_item, "task_url": task_url, "project_id": project_id}
        if attachment_uploads["total_count"]:
            data["attachment_uploads"] = attachment_uploads
        return ToolResult(
            ok=True,
            tool_name=TOOL_NAME,
            message=message,
            data=data,
            suggested_actions=_success_actions(
                context,
                title,
                task_url,
                project_name,
                self.settings,
            ),
        )


def build_pmgo_backend_client(settings: Settings) -> PmgoBackendClient:
    return PmgoBackendClient(
        base_url=settings.pmgo_backend_base_url,
        key_id=settings.pmgo_backend_hmac_key_id,
        secret=settings.pmgo_backend_hmac_secret,
    )


def _context_now(context: dict[str, Any]) -> datetime:
    value = context.get("now")
    if isinstance(value, datetime):
        return value
    return datetime.now(timezone.utc)


def _message_created_at(context: dict[str, Any]) -> datetime | None:
    raw_payload = context.get("raw_payload") if isinstance(context.get("raw_payload"), dict) else {}
    for key in (
        "message_created_at",
        "created_at",
        "create_at",
        "createAt",
        "msg_create_time",
        "msgCreateTime",
    ):
        value = context.get(key)
        if value is None and isinstance(raw_payload, dict):
            value = raw_payload.get(key)
        parsed = _parse_datetime_value(value)
        if parsed is not None:
            return parsed
    return None


def _parse_datetime_value(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, int | float):
        raw_value = float(value)
        if raw_value > 10_000_000_000:
            raw_value = raw_value / 1000
        return datetime.fromtimestamp(raw_value, tz=timezone.utc)
    if isinstance(value, str) and value.strip():
        stripped = value.strip()
        try:
            raw_value = float(stripped)
        except ValueError:
            try:
                return datetime.fromisoformat(stripped.replace("Z", "+00:00"))
            except ValueError:
                return None
        if raw_value > 10_000_000_000:
            raw_value = raw_value / 1000
        return datetime.fromtimestamp(raw_value, tz=timezone.utc)
    return None


def _is_pending_expired(expires_at: datetime | None, now: datetime) -> bool:
    if expires_at is None:
        return False
    normalized_expires_at = expires_at
    if normalized_expires_at.tzinfo is None and now.tzinfo is not None:
        normalized_expires_at = normalized_expires_at.replace(tzinfo=now.tzinfo)
    return now > normalized_expires_at


def _message_id(context: dict[str, Any]) -> str:
    return str(
        context.get("msg_id")
        or f"local-{_sender_user_id(context)}-{context.get('conversation_id')}"
    )


def _sender_user_id(context: dict[str, Any]) -> str:
    return str(context.get("sender_staff_id") or context.get("user_id") or "")


def _clarification_key(context: dict[str, Any]) -> str:
    return f"{context.get('conversation_id') or ''}:{_sender_user_id(context)}"


def _is_task_creation_intent(text: str) -> bool:
    return bool(TASK_INTENT_PATTERN.search(text or ""))


def _is_confident(extraction: PmgoProjectExtraction, threshold: float) -> bool:
    return bool(extraction.project_id) and extraction.confidence >= threshold


def _clean_title(text: str) -> str:
    cleaned = LEADING_AT_PATTERN.sub("", text or "", count=1).strip()
    return cleaned or "钉钉任务"


def _project_name(projects: list[dict[str, Any]], project_id: str | None) -> str | None:
    for project in projects:
        if str(project.get("projectId") or "") == (project_id or ""):
            return str(project.get("projectName") or "")
    return None


def _project_candidates(extraction: PmgoProjectExtraction) -> list[dict[str, object]]:
    return [
        {
            "project_id": candidate.project_id,
            "project_name": candidate.project_name,
            "score": round(candidate.score, 6),
        }
        for candidate in extraction.candidates[:3]
    ]


def _stored_project_candidates(record: Any) -> list[dict[str, object]]:
    raw_candidates = getattr(record, "project_candidates_json", None)
    if not isinstance(raw_candidates, list):
        return []
    candidates: list[dict[str, object]] = []
    for item in raw_candidates[:3]:
        if not isinstance(item, dict):
            continue
        project_id = str(item.get("project_id") or "")
        project_name = str(item.get("project_name") or "")
        if not project_id or not project_name:
            continue
        candidates.append(
            {
                "project_id": project_id,
                "project_name": project_name,
                "score": item.get("score") or 0,
            }
        )
    return candidates


def _selected_pending_project(record: Any, message_text: str) -> dict[str, str] | None:
    if record is None:
        return None
    selection_index = _candidate_selection_index(message_text)
    if selection_index is None:
        return None
    candidates = _stored_project_candidates(record)
    if selection_index >= len(candidates):
        return None
    candidate = candidates[selection_index]
    return {
        "project_id": str(candidate["project_id"]),
        "project_name": str(candidate["project_name"]),
    }


def _candidate_selection_index(message_text: str) -> int | None:
    cleaned_text = LEADING_AT_PATTERN.sub("", message_text or "", count=1).strip()
    match = PROJECT_CANDIDATE_SELECTION_PATTERN.match(cleaned_text)
    if match is None:
        return None
    raw_index = match.group(1)
    index_by_text = {"1": 0, "2": 1, "3": 2, "一": 0, "二": 1, "三": 2}
    return index_by_text.get(raw_index)


def _upload_message_attachments(
    *,
    context: dict[str, Any],
    settings: Settings,
    pmgo_client: Any,
    work_item_id: str,
    attachments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    attachments = attachments if attachments is not None else _message_attachments(context)
    result: dict[str, Any] = {
        "total_count": len(attachments),
        "success_count": 0,
        "failed_count": 0,
        "items": [],
    }
    if not attachments:
        return result
    downloader = context.get("dingtalk_file_downloader") or build_dingtalk_message_file_downloader(
        settings
    )
    for attachment in attachments:
        source_attachment_id = str(attachment.get("source_attachment_id") or "")
        file_name = str(attachment.get("file_name") or "dingtalk-image.jpg")
        try:
            downloaded = downloader.download_attachment(attachment)
            downloaded_file_name = _downloaded_file_name(downloaded) or file_name
            content = _downloaded_content(downloaded)
            pmgo_client.upload_work_item_attachment(
                work_item_id=work_item_id,
                file_name=downloaded_file_name,
                content=content,
                source_attachment_id=source_attachment_id,
            )
        except Exception as exc:
            result["failed_count"] += 1
            result["items"].append(
                {
                    "source_attachment_id": source_attachment_id,
                    "ok": False,
                    "error_code": getattr(exc, "code", exc.__class__.__name__),
                }
            )
            continue
        result["success_count"] += 1
        result["items"].append(
            {
                "source_attachment_id": source_attachment_id,
                "ok": True,
                "file_name": downloaded_file_name,
            }
        )
    return result


def _message_attachments(context: dict[str, Any]) -> list[dict[str, Any]]:
    raw_attachments = (
        context.get("dingtalk_attachments")
        or context.get("message_attachments")
        or []
    )
    attachments: list[dict[str, Any]] = []
    for item in raw_attachments:
        if hasattr(item, "model_dump"):
            item = item.model_dump()
        if not isinstance(item, dict):
            continue
        if item.get("kind") != "image":
            continue
        attachments.append(item)
    return attachments


def _downloaded_file_name(downloaded: Any) -> str | None:
    if isinstance(downloaded, dict):
        value = downloaded.get("file_name")
    else:
        value = getattr(downloaded, "file_name", None)
    return str(value) if value else None


def _downloaded_content(downloaded: Any) -> bytes:
    if isinstance(downloaded, dict):
        content = downloaded.get("content")
    else:
        content = getattr(downloaded, "content", None)
    if not isinstance(content, bytes):
        raise ValueError("downloaded attachment content must be bytes")
    return content


def _success_actions(
    context: dict[str, Any],
    title: str,
    task_url: str,
    project_name: str | None,
    settings: Settings,
) -> list[ActionDirective]:
    sender_id = _sender_user_id(context)
    sender_name = str(context.get("sender_nick") or sender_id)
    group_content = f"任务创建成功：{title}\n{task_url}".strip()
    actions = [
        ActionDirective(
            action="SESSION_REPLY",
            message_type="markdown",
            content=group_content,
            at_user_ids=[sender_id] if sender_id else [],
        )
    ]
    admin_user_ids = _csv(settings.pmgo_task_admin_user_ids)
    admin_names = _csv(settings.pmgo_task_admin_display_names)
    if not admin_user_ids:
        admin_user_ids = ["example_approver_userid_b", "example_approver_userid_a"]
        admin_names = ["示例审批人 B", "示例审批人 A"]
    for index, user_id in enumerate(admin_user_ids):
        display_name = admin_names[index] if index < len(admin_names) else user_id
        actions.append(
            ActionDirective(
                action="PRIVATE_REPLY",
                message_type="markdown",
                target_user_id=user_id,
                content=(
                    f"{sender_name} 创建了任务：{title}\n"
                    f"项目：{project_name or '未知'}\n"
                    f"链接：{task_url}\n"
                    f"通知对象：{display_name}"
                ),
            )
        )
    return actions


def _csv(value: str) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


def _project_clarification_result(
    context: dict[str, Any],
    project_candidates: list[dict[str, object]] | None = None,
) -> ToolResult:
    candidates = project_candidates or []
    if candidates:
        candidate_lines = "\n".join(
            f"{index}. {candidate['project_name']}"
            for index, candidate in enumerate(candidates[:3], start=1)
        )
        content = (
            "我还没能确定所属项目，请回复项目名称，或直接回复序号选择：\n"
            f"{candidate_lines}\n"
            "如果都不是，请直接回复正确项目名称；如果仍无法识别，我会先放入未知产品项目。"
        )
    else:
        content = "我还没识别出所属项目，请补充项目名称；如果仍无法识别，我会先放入未知产品项目。"
    sender_id = _sender_user_id(context)
    return ToolResult(
        ok=False,
        tool_name=TOOL_NAME,
        message=content,
        error_code="PMGO_PROJECT_NEEDS_CLARIFICATION",
        suggested_actions=[
            ActionDirective(
                action="SESSION_REPLY",
                message_type="text",
                content=content,
                at_user_ids=[sender_id] if sender_id else [],
            )
        ],
    )


def _created_result_from_record(record: Any) -> ToolResult:
    result = record.result_json if isinstance(record.result_json, dict) else {}
    work_item = result.get("workItem") if isinstance(result.get("workItem"), dict) else {}
    task_url = record.task_url or str(result.get("taskUrl") or "")
    work_item_no = str(work_item.get("workItemNo") or "")
    title = record.normalized_title
    message = f"该消息已创建过任务：{work_item_no} {title}\n{task_url}".strip()
    return ToolResult(
        ok=True,
        tool_name=TOOL_NAME,
        message=message,
        data={
            "work_item": work_item,
            "task_url": task_url,
            "project_id": record.project_id,
            "deduplicated": True,
        },
        suggested_actions=[],
    )


def _error(code: str, message: str, details: dict[str, Any] | None = None) -> ToolResult:
    return ToolResult(
        ok=False,
        tool_name=TOOL_NAME,
        message=message,
        error_code=code,
        data=details or {},
    )
