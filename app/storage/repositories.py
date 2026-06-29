from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.storage.models import (
    ActivationCallbackNonce,
    ActivationCodeRequest,
    AuditLog,
    DingTalkAuthState,
    DingTalkUserAuthorization,
    DownloadFile,
    MemoryTurn,
    Message,
    PmgoTaskBatch,
    PmgoTaskRequest,
    SessionRecord,
    Task,
)


class RepositoryBase:
    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    @contextmanager
    def session_scope(engine: Engine) -> Iterator[Session]:
        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
        session = factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


class MessageRepository(RepositoryBase):
    def save_message(
        self,
        *,
        msg_id: str,
        conversation_id: str,
        conversation_type: str,
        conversation_title: str | None = None,
        sender_staff_id: str | None = None,
        sender_nick: str | None = None,
        msgtype: str,
        text_content: str | None = None,
        raw_payload: dict[str, object],
    ) -> Message:
        existing = self.get_by_msg_id(msg_id)
        if existing is not None:
            return existing

        message = Message(
            msg_id=msg_id,
            conversation_id=conversation_id,
            conversation_type=conversation_type,
            conversation_title=conversation_title,
            sender_staff_id=sender_staff_id,
            sender_nick=sender_nick,
            msgtype=msgtype,
            text_content=text_content,
            raw_payload_json=raw_payload,
        )
        self.session.add(message)
        self.session.flush()
        return message

    def exists_msg_id(self, msg_id: str) -> bool:
        return self.get_by_msg_id(msg_id) is not None

    def get_by_msg_id(self, msg_id: str) -> Message | None:
        statement = select(Message).where(Message.msg_id == msg_id)
        return self.session.execute(statement).scalar_one_or_none()


class SessionRepository(RepositoryBase):
    def upsert_session(
        self,
        *,
        conversation_id: str,
        conversation_type: str,
        sender_staff_id: str | None,
        session_webhook_redacted: str | None,
        session_webhook_encrypted_or_raw_dev: str | None,
        session_webhook_expired_time: datetime | None,
    ) -> SessionRecord:
        session_record = self.get_session(conversation_id, sender_staff_id)
        if session_record is None:
            session_record = SessionRecord(
                conversation_id=conversation_id,
                conversation_type=conversation_type,
                sender_staff_id=sender_staff_id,
            )
            self.session.add(session_record)

        session_record.conversation_type = conversation_type
        session_record.session_webhook_redacted = session_webhook_redacted
        session_record.session_webhook_encrypted_or_raw_dev = session_webhook_encrypted_or_raw_dev
        session_record.session_webhook_expired_time = session_webhook_expired_time
        self.session.flush()
        return session_record

    def get_session(
        self,
        conversation_id: str,
        sender_staff_id: str | None,
    ) -> SessionRecord | None:
        statement = select(SessionRecord).where(
            SessionRecord.conversation_id == conversation_id,
            SessionRecord.sender_staff_id == sender_staff_id,
        )
        return self.session.execute(statement).scalar_one_or_none()


class MemoryTurnRepository(RepositoryBase):
    def create_turn(
        self,
        *,
        conversation_id: str,
        conversation_type: str,
        sender_staff_id: str | None,
        thread_id: str,
        user_text: str,
        assistant_text: str,
        tool_name: str | None,
    ) -> MemoryTurn:
        turn = MemoryTurn(
            conversation_id=conversation_id,
            conversation_type=conversation_type,
            sender_staff_id=sender_staff_id,
            thread_id=thread_id,
            user_text=user_text,
            assistant_text=assistant_text,
            tool_name=tool_name,
        )
        self.session.add(turn)
        self.session.flush()
        return turn

    def list_recent(
        self,
        *,
        conversation_id: str,
        sender_staff_id: str | None,
        limit: int,
    ) -> list[MemoryTurn]:
        statement = (
            select(MemoryTurn)
            .where(MemoryTurn.conversation_id == conversation_id)
            .where(MemoryTurn.sender_staff_id == sender_staff_id)
            .order_by(MemoryTurn.created_at.desc(), MemoryTurn.id.desc())
            .limit(limit)
        )
        return list(reversed(self.session.execute(statement).scalars().all()))

    def delete_scope(
        self,
        *,
        conversation_id: str,
        sender_staff_id: str | None,
    ) -> int:
        turns = self.list_recent(
            conversation_id=conversation_id,
            sender_staff_id=sender_staff_id,
            limit=10000,
        )
        count = len(turns)
        for turn in turns:
            self.session.delete(turn)
        self.session.flush()
        return count


class TaskRepository(RepositoryBase):
    def create_task(
        self,
        *,
        task_no: str,
        msg_id: str | None,
        conversation_id: str,
        sender_staff_id: str | None,
        status: str,
        intent: str | None = None,
        tool_name: str | None = None,
        tool_args: dict[str, object] | None = None,
        risk_level: str | None = None,
        need_confirmation: bool = False,
    ) -> Task:
        task = Task(
            task_no=task_no,
            msg_id=msg_id,
            conversation_id=conversation_id,
            sender_staff_id=sender_staff_id,
            status=status,
            intent=intent,
            tool_name=tool_name,
            tool_args_json=tool_args,
            risk_level=risk_level,
            need_confirmation=need_confirmation,
        )
        self.session.add(task)
        self.session.flush()
        return task

    def get_by_task_no(self, task_no: str) -> Task | None:
        statement = select(Task).where(Task.task_no == task_no)
        return self.session.execute(statement).scalar_one_or_none()

    def update_result(
        self,
        task_no: str,
        *,
        result: dict[str, object] | None = None,
        status: str | None = None,
        error_message: str | None = None,
    ) -> Task | None:
        task = self.get_by_task_no(task_no)
        if task is None:
            return None
        if result is not None:
            task.result_json = result
        if status is not None:
            task.status = status
        if error_message is not None:
            task.error_message = error_message
        self.session.flush()
        return task


class AuditLogRepository(RepositoryBase):
    def create_log(
        self,
        *,
        task_no: str | None,
        sender_staff_id: str | None,
        conversation_id: str | None,
        action: str,
        tool_name: str | None = None,
        input_summary: dict[str, object] | None = None,
        output_summary: dict[str, object] | None = None,
        success: bool = True,
    ) -> AuditLog:
        audit_log = AuditLog(
            task_no=task_no,
            sender_staff_id=sender_staff_id,
            conversation_id=conversation_id,
            action=action,
            tool_name=tool_name,
            input_summary_json=input_summary,
            output_summary_json=output_summary,
            success=success,
        )
        self.session.add(audit_log)
        self.session.flush()
        return audit_log

    def list_by_task_no(self, task_no: str) -> list[AuditLog]:
        statement = select(AuditLog).where(AuditLog.task_no == task_no).order_by(AuditLog.id)
        return list(self.session.execute(statement).scalars())


class DownloadFileRepository(RepositoryBase):
    def get_by_file_id(self, file_id: str) -> DownloadFile | None:
        statement = select(DownloadFile).where(DownloadFile.file_id == file_id)
        return self.session.execute(statement).scalar_one_or_none()

    def upsert_download_file(
        self,
        *,
        file_id: str,
        file_name: str,
        file_path: str,
        file_size: int,
        packaged_at: datetime,
        source_mtime_ns: int,
    ) -> DownloadFile:
        download_file = self.get_by_file_id(file_id)
        if download_file is None:
            download_file = DownloadFile(
                file_id=file_id,
                file_name=file_name,
                file_path=file_path,
                file_size=file_size,
                packaged_at=packaged_at,
                source_mtime_ns=source_mtime_ns,
                download_count=0,
            )
            self.session.add(download_file)
        else:
            download_file.file_name = file_name
            download_file.file_path = file_path
            download_file.file_size = file_size
            download_file.packaged_at = packaged_at
            download_file.source_mtime_ns = source_mtime_ns
        self.session.flush()
        return download_file

    def increment_download_count(self, file_id: str) -> DownloadFile | None:
        download_file = self.get_by_file_id(file_id)
        if download_file is None:
            return None
        download_file.download_count += 1
        self.session.flush()
        return download_file


class DingTalkUserAuthorizationRepository(RepositoryBase):
    def get_by_user_id(self, user_id: str) -> DingTalkUserAuthorization | None:
        statement = select(DingTalkUserAuthorization).where(
            DingTalkUserAuthorization.user_id == user_id
        )
        return self.session.execute(statement).scalar_one_or_none()

    def upsert_authorization(
        self,
        *,
        user_id: str,
        union_id: str,
        open_id: str | None,
        corp_id: str | None,
        scopes: str,
        access_token: str,
        refresh_token: str,
        access_token_expires_at: datetime,
        refresh_token_expires_at: datetime,
        last_authorized_at: datetime,
    ) -> DingTalkUserAuthorization:
        authorization = self.get_by_user_id(user_id)
        if authorization is None:
            authorization = DingTalkUserAuthorization(user_id=user_id)
            self.session.add(authorization)

        authorization.union_id = union_id
        authorization.open_id = open_id
        authorization.corp_id = corp_id
        authorization.scopes = scopes
        authorization.access_token_encrypted_or_raw_dev = access_token
        authorization.refresh_token_encrypted_or_raw_dev = refresh_token
        authorization.access_token_expires_at = access_token_expires_at
        authorization.refresh_token_expires_at = refresh_token_expires_at
        authorization.last_authorized_at = last_authorized_at
        self.session.flush()
        return authorization


class DingTalkAuthStateRepository(RepositoryBase):
    def create_state(
        self,
        *,
        state: str,
        target_user_id: str,
        scopes: str,
        expires_at: datetime,
    ) -> DingTalkAuthState:
        auth_state = DingTalkAuthState(
            state=state,
            target_user_id=target_user_id,
            scopes=scopes,
            status="PENDING",
            expires_at=expires_at,
        )
        self.session.add(auth_state)
        self.session.flush()
        return auth_state

    def get_state(self, state: str) -> DingTalkAuthState | None:
        statement = select(DingTalkAuthState).where(DingTalkAuthState.state == state)
        return self.session.execute(statement).scalar_one_or_none()

    @staticmethod
    def is_expired(auth_state: DingTalkAuthState, now: datetime) -> bool:
        expires_at = auth_state.expires_at
        if expires_at.tzinfo is None and now.tzinfo is not None:
            expires_at = expires_at.replace(tzinfo=now.tzinfo)
        return now > expires_at

    def mark_used(self, state: str, *, used_at: datetime) -> DingTalkAuthState | None:
        auth_state = self.get_state(state)
        if auth_state is None:
            return None
        auth_state.status = "USED"
        auth_state.used_at = used_at
        self.session.flush()
        return auth_state

    def mark_failed(
        self,
        state: str,
        *,
        error_message: str,
    ) -> DingTalkAuthState | None:
        auth_state = self.get_state(state)
        if auth_state is None:
            return None
        auth_state.status = "FAILED"
        auth_state.error_message = error_message
        self.session.flush()
        return auth_state

    def mark_expired(
        self,
        state: str,
        *,
        error_message: str,
    ) -> DingTalkAuthState | None:
        auth_state = self.get_state(state)
        if auth_state is None:
            return None
        auth_state.status = "EXPIRED"
        auth_state.error_message = error_message
        self.session.flush()
        return auth_state


class ActivationCodeRequestRepository(RepositoryBase):
    def create_request(
        self,
        *,
        request_no: str,
        msg_id: str | None,
        conversation_id: str,
        open_conversation_id: str,
        sender_staff_id: str | None,
        sender_nick: str | None,
        project_name: str,
        reason: str,
        quantity: int,
        applied_at: datetime,
        due_time: datetime,
        external_request_id: str | None,
        approval_url_redacted: str | None,
        todo_tasks: list[dict[str, object]],
    ) -> ActivationCodeRequest:
        existing = self.get_by_request_no(request_no)
        if existing is not None:
            return existing
        request_record = ActivationCodeRequest(
            request_no=request_no,
            msg_id=msg_id,
            conversation_id=conversation_id,
            open_conversation_id=open_conversation_id,
            sender_staff_id=sender_staff_id,
            sender_nick=sender_nick,
            project_name=project_name,
            reason=reason,
            quantity=quantity,
            applied_at=applied_at,
            due_time=due_time,
            external_request_id=external_request_id,
            approval_url_redacted=approval_url_redacted,
            todo_tasks_json=todo_tasks,
            status="PENDING",
            notification_status="PENDING",
        )
        self.session.add(request_record)
        self.session.flush()
        return request_record

    def get_by_request_no(self, request_no: str) -> ActivationCodeRequest | None:
        statement = select(ActivationCodeRequest).where(
            ActivationCodeRequest.request_no == request_no
        )
        return self.session.execute(statement).scalar_one_or_none()

    def get_by_msg_id(self, msg_id: str) -> ActivationCodeRequest | None:
        statement = select(ActivationCodeRequest).where(ActivationCodeRequest.msg_id == msg_id)
        return self.session.execute(statement).scalar_one_or_none()

    def update_approval_metadata(
        self,
        request_no: str,
        *,
        external_request_id: str | None,
        approval_url_redacted: str | None,
    ) -> ActivationCodeRequest | None:
        request_record = self.get_by_request_no(request_no)
        if request_record is None:
            return None
        request_record.external_request_id = external_request_id
        request_record.approval_url_redacted = approval_url_redacted
        request_record.error_message = None
        self.session.flush()
        return request_record

    def update_todo_tasks(
        self,
        request_no: str,
        *,
        todo_tasks: list[dict[str, object]],
        clear_error: bool = True,
    ) -> ActivationCodeRequest | None:
        request_record = self.get_by_request_no(request_no)
        if request_record is None:
            return None
        request_record.todo_tasks_json = todo_tasks
        if clear_error:
            request_record.error_message = None
        self.session.flush()
        return request_record

    def mark_notification_error(
        self,
        request_no: str,
        *,
        error_message: str,
    ) -> ActivationCodeRequest | None:
        request_record = self.get_by_request_no(request_no)
        if request_record is None:
            return None
        request_record.error_message = error_message
        self.session.flush()
        return request_record

    def mark_approved(
        self,
        request_no: str,
        *,
        notification_status: str,
        result_summary: dict[str, object] | None = None,
    ) -> ActivationCodeRequest | None:
        request_record = self.get_by_request_no(request_no)
        if request_record is None:
            return None
        request_record.status = "APPROVED"
        request_record.notification_status = notification_status
        request_record.result_summary_json = result_summary
        request_record.error_message = None
        self.session.flush()
        return request_record

    def mark_rejected(
        self,
        request_no: str,
        *,
        notification_status: str,
        reject_reason: str,
        result_summary: dict[str, object] | None = None,
    ) -> ActivationCodeRequest | None:
        request_record = self.get_by_request_no(request_no)
        if request_record is None:
            return None
        request_record.status = "REJECTED"
        request_record.notification_status = notification_status
        request_record.result_summary_json = result_summary
        request_record.error_message = reject_reason
        self.session.flush()
        return request_record

    def mark_notification_failed(
        self,
        request_no: str,
        *,
        error_message: str,
    ) -> ActivationCodeRequest | None:
        request_record = self.get_by_request_no(request_no)
        if request_record is None:
            return None
        request_record.notification_status = "FAILED"
        request_record.error_message = error_message
        self.session.flush()
        return request_record


class ActivationCallbackNonceRepository(RepositoryBase):
    def record_nonce(self, key_id: str, nonce: str, *, seen_at: datetime) -> bool:
        if self.exists_nonce(key_id, nonce):
            return False
        nonce_record = ActivationCallbackNonce(key_id=key_id, nonce=nonce, seen_at=seen_at)
        self.session.add(nonce_record)
        try:
            self.session.flush()
        except IntegrityError:
            self.session.rollback()
            return False
        return True

    def exists_nonce(self, key_id: str, nonce: str) -> bool:
        statement = select(ActivationCallbackNonce).where(
            ActivationCallbackNonce.key_id == key_id,
            ActivationCallbackNonce.nonce == nonce,
        )
        return self.session.execute(statement).scalar_one_or_none() is not None


class PmgoTaskRequestRepository(RepositoryBase):
    def create_request(
        self,
        *,
        msg_id: str,
        conversation_id: str,
        conversation_type: str,
        sender_staff_id: str | None,
        sender_nick: str | None,
        source_message_text: str,
        normalized_title: str,
        project_id: str | None,
        project_name: str | None,
        status: str,
        clarification_key: str,
        message_attachments: list[dict[str, object]] | None = None,
        project_candidates: list[dict[str, object]] | None = None,
        expires_at: datetime | None = None,
    ) -> PmgoTaskRequest:
        existing = self.get_by_msg_id(msg_id)
        if existing is not None:
            return existing
        request = PmgoTaskRequest(
            msg_id=msg_id,
            conversation_id=conversation_id,
            conversation_type=conversation_type,
            sender_staff_id=sender_staff_id,
            sender_nick=sender_nick,
            source_message_text=source_message_text,
            normalized_title=normalized_title,
            message_attachments_json=message_attachments,
            project_candidates_json=project_candidates,
            project_id=project_id,
            project_name=project_name,
            status=status,
            clarification_key=clarification_key,
            expires_at=expires_at,
        )
        self.session.add(request)
        self.session.flush()
        return request

    def get_by_msg_id(self, msg_id: str) -> PmgoTaskRequest | None:
        statement = select(PmgoTaskRequest).where(PmgoTaskRequest.msg_id == msg_id)
        return self.session.execute(statement).scalar_one_or_none()

    def get_active_pending(
        self,
        clarification_key: str,
        *,
        now: datetime,
    ) -> PmgoTaskRequest | None:
        statement = (
            select(PmgoTaskRequest)
            .where(PmgoTaskRequest.clarification_key == clarification_key)
            .where(PmgoTaskRequest.status == "WAITING_PROJECT")
            .order_by(PmgoTaskRequest.created_at.desc())
            .limit(1)
        )
        request = self.session.execute(statement).scalar_one_or_none()
        if request is None:
            return None
        expires_at = request.expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None and now.tzinfo is not None:
                expires_at = expires_at.replace(tzinfo=now.tzinfo)
            if now > expires_at:
                request.status = "EXPIRED"
                self.session.flush()
                return None
        return request

    def mark_created(
        self,
        msg_id: str,
        *,
        project_id: str,
        project_name: str | None,
        pmgo_work_item_id: str | None,
        task_url: str | None,
        result: dict[str, object],
    ) -> PmgoTaskRequest | None:
        request = self.get_by_msg_id(msg_id)
        if request is None:
            return None
        request.status = "CREATED"
        request.project_id = project_id
        request.project_name = project_name
        request.pmgo_work_item_id = pmgo_work_item_id
        request.task_url = task_url
        request.result_json = result
        request.error_message = None
        self.session.flush()
        return request


class PmgoTaskBatchRepository(RepositoryBase):
    def create_batch(
        self,
        *,
        batch_no: str,
        msg_id: str,
        conversation_id: str,
        conversation_type: str,
        sender_staff_id: str | None,
        sender_nick: str | None,
        source_message_text: str,
        project_id: str | None,
        project_name: str | None,
        status: str,
        clarification_key: str,
        expires_at: datetime | None = None,
        split_items: list[dict[str, object]] | None = None,
    ) -> PmgoTaskBatch:
        existing = self.get_by_msg_id(msg_id)
        if existing is not None:
            return existing
        batch = PmgoTaskBatch(
            batch_no=batch_no,
            msg_id=msg_id,
            conversation_id=conversation_id,
            conversation_type=conversation_type,
            sender_staff_id=sender_staff_id,
            sender_nick=sender_nick,
            source_message_text=source_message_text,
            project_id=project_id,
            project_name=project_name,
            status=status,
            clarification_key=clarification_key,
            expires_at=expires_at,
            split_items_json=split_items,
        )
        self.session.add(batch)
        self.session.flush()
        return batch

    def get_by_msg_id(self, msg_id: str) -> PmgoTaskBatch | None:
        statement = select(PmgoTaskBatch).where(PmgoTaskBatch.msg_id == msg_id)
        return self.session.execute(statement).scalar_one_or_none()

    def get_by_batch_no(self, batch_no: str) -> PmgoTaskBatch | None:
        statement = select(PmgoTaskBatch).where(PmgoTaskBatch.batch_no == batch_no)
        return self.session.execute(statement).scalar_one_or_none()

    def get_active_pending_project(
        self,
        clarification_key: str,
        *,
        now: datetime,
    ) -> PmgoTaskBatch | None:
        statement = (
            select(PmgoTaskBatch)
            .where(PmgoTaskBatch.clarification_key == clarification_key)
            .where(PmgoTaskBatch.status == "WAITING_PROJECT")
            .order_by(PmgoTaskBatch.created_at.desc())
            .limit(1)
        )
        batch = self.session.execute(statement).scalar_one_or_none()
        if batch is None:
            return None
        expires_at = batch.expires_at
        if expires_at is not None:
            if expires_at.tzinfo is None and now.tzinfo is not None:
                expires_at = expires_at.replace(tzinfo=now.tzinfo)
            if now > expires_at:
                batch.status = "EXPIRED"
                self.session.flush()
                return None
        return batch

    def mark_waiting_confirmation(
        self,
        batch_no: str,
        *,
        project_id: str,
        project_name: str | None,
        split_items: list[dict[str, object]],
        confirmation_task_no: str,
    ) -> PmgoTaskBatch | None:
        batch = self.get_by_batch_no(batch_no)
        if batch is None:
            return None
        batch.status = "WAITING_CONFIRMATION"
        batch.project_id = project_id
        batch.project_name = project_name
        batch.split_items_json = split_items
        batch.confirmation_task_no = confirmation_task_no
        batch.error_message = None
        self.session.flush()
        return batch

    def update_result(
        self,
        batch_no: str,
        *,
        status: str,
        result: dict[str, object],
        error_message: str | None = None,
    ) -> PmgoTaskBatch | None:
        batch = self.get_by_batch_no(batch_no)
        if batch is None:
            return None
        batch.status = status
        batch.result_json = result
        batch.error_message = error_message
        self.session.flush()
        return batch
