import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import Settings
from app.policy.loader import PolicyConfig
from app.storage.db import get_engine
from app.storage.models import Task
from app.storage.repositories import RepositoryBase, TaskRepository

CONFIRM_PATTERN = re.compile(r"^\s*(确认|取消)(?:\s+([A-Za-z0-9_.:-]+))?\s*$")


@dataclass(frozen=True)
class ConfirmationCommand:
    action: str
    task_no: str | None


@dataclass(frozen=True)
class ConfirmationResult:
    ok: bool
    action: str | None
    task_no: str | None
    message: str
    code: str | None = None
    skip_confirmation_gate: bool = False
    task: Task | None = None


class ConfirmationManager:
    def __init__(
        self,
        *,
        settings: Settings,
        policy: PolicyConfig,
        expiry_minutes: int = 10,
    ) -> None:
        self.settings = settings
        self.policy = policy
        self.expiry_minutes = expiry_minutes

    def parse_command(self, text: str) -> ConfirmationCommand | None:
        match = CONFIRM_PATTERN.fullmatch(text)
        if match is None:
            return None
        action_text, task_no = match.groups()
        action = "confirm" if action_text == "确认" else "cancel"
        return ConfirmationCommand(action=action, task_no=task_no)

    def create_pending_task(
        self,
        *,
        msg_id: str,
        conversation_id: str,
        sender_staff_id: str,
        intent: str,
        tool_name: str,
        tool_args: dict[str, object],
        risk_level: str,
        now: datetime | None = None,
    ) -> str:
        current = now or datetime.now(timezone.utc)
        expires_at = current + timedelta(minutes=self.expiry_minutes)
        task_no = f"task-{uuid.uuid4().hex[:12]}"
        engine = get_engine(self.settings.database_url)
        with TaskRepository.session_scope(engine) as session:
            repository = TaskRepository(session)
            task = repository.create_task(
                task_no=task_no,
                msg_id=msg_id,
                conversation_id=conversation_id,
                sender_staff_id=sender_staff_id,
                status="PENDING_CONFIRMATION",
                intent=intent,
                tool_name=tool_name,
                tool_args=tool_args,
                risk_level=risk_level,
                need_confirmation=True,
            )
            task.result_json = {"expires_at": expires_at.isoformat()}
        return task_no

    def handle_text(
        self,
        text: str,
        *,
        sender_staff_id: str,
        conversation_id: str | None = None,
        now: datetime | None = None,
    ) -> ConfirmationResult:
        command = self.parse_command(text)
        if command is None:
            return ConfirmationResult(
                ok=False,
                action=None,
                task_no=None,
                message="不是确认指令",
                code="CONFIRMATION_NOT_COMMAND",
            )

        engine = get_engine(self.settings.database_url)
        with RepositoryBase.session_scope(engine) as session:
            if command.task_no is None:
                resolved = self._resolve_short_command(
                    command,
                    session=session,
                    sender_staff_id=sender_staff_id,
                    conversation_id=conversation_id,
                    now=now or datetime.now(timezone.utc),
                )
                if isinstance(resolved, ConfirmationResult):
                    return resolved
                task = resolved
            else:
                task = session.execute(
                    select(Task).where(Task.task_no == command.task_no)
                ).scalar_one_or_none()
            if task is None:
                return self._error(command, "任务不存在", "CONFIRMATION_NOT_FOUND")
            if task.status != "PENDING_CONFIRMATION":
                return self._error(command, "任务不在待确认状态", "CONFIRMATION_NOT_PENDING")
            if conversation_id is not None and task.conversation_id != conversation_id:
                return self._error(
                    command,
                    "任务不属于当前会话",
                    "CONFIRMATION_CONVERSATION_MISMATCH",
                )
            if not self._can_confirm(task, sender_staff_id):
                return self._error(command, "无权确认该任务", "CONFIRMATION_FORBIDDEN")
            if self._is_expired(task, now or datetime.now(timezone.utc)):
                task.status = "EXPIRED"
                return self._error(command, "任务已过期", "CONFIRMATION_EXPIRED")

            if command.action == "cancel":
                task.status = "CANCELLED"
                return ConfirmationResult(
                    ok=True,
                    action="cancel",
                    task_no=task.task_no,
                    message="已取消任务",
                    task=task,
                )

            task.status = "CONFIRMED"
            return ConfirmationResult(
                ok=True,
                action="confirm",
                task_no=task.task_no,
                message="已确认任务",
                skip_confirmation_gate=True,
                task=task,
            )

    def _resolve_short_command(
        self,
        command: ConfirmationCommand,
        *,
        session,
        sender_staff_id: str,
        conversation_id: str | None,
        now: datetime,
    ) -> Task | ConfirmationResult:
        if not conversation_id:
            return self._error(command, "当前没有待确认任务", "CONFIRMATION_NOT_FOUND")
        statement = (
            select(Task)
            .where(Task.status == "PENDING_CONFIRMATION")
            .where(Task.conversation_id == conversation_id)
            .where(Task.sender_staff_id == sender_staff_id)
            .order_by(Task.created_at.desc(), Task.id.desc())
        )
        candidates = list(session.execute(statement).scalars())
        active_tasks: list[Task] = []
        for task in candidates:
            if self._is_expired(task, now):
                task.status = "EXPIRED"
                continue
            active_tasks.append(task)
        if not active_tasks:
            return self._error(command, "当前没有待确认任务", "CONFIRMATION_NOT_FOUND")
        if len(active_tasks) > 1:
            task_list = "、".join(task.task_no for task in active_tasks)
            return self._error(
                command,
                f"存在多个待确认任务，请回复：确认 task-xxxx / 取消 task-xxxx。待确认：{task_list}",
                "CONFIRMATION_AMBIGUOUS",
            )
        return active_tasks[0]

    def _can_confirm(self, task: Task, sender_staff_id: str) -> bool:
        if sender_staff_id == task.sender_staff_id:
            return True
        user_policy = self.policy.users.get(sender_staff_id, {})
        return "admin" in set(user_policy.get("roles", []))

    @staticmethod
    def _is_expired(task: Task, now: datetime) -> bool:
        expires_at_text = (task.result_json or {}).get("expires_at")
        if not isinstance(expires_at_text, str):
            return False
        expires_at = datetime.fromisoformat(expires_at_text)
        return now > expires_at

    @staticmethod
    def _error(
        command: ConfirmationCommand,
        message: str,
        code: str,
    ) -> ConfirmationResult:
        return ConfirmationResult(
            ok=False,
            action=command.action,
            task_no=command.task_no,
            message=message,
            code=code,
        )
