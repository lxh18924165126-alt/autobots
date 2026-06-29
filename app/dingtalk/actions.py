from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.dingtalk.media import DingTalkMediaClient
from app.dingtalk.sender import DingTalkSender
from app.dingtalk.token import DingTalkAccessTokenClient
from app.tools.schemas import ActionDirective
from app.utils.paths import ensure_child_path

ALLOWED_FILE_TYPES = {"xlsx", "pdf", "zip", "rar", "doc", "docx", "png", "jpg", "jpeg"}


def build_dingtalk_action_executor(settings: Settings) -> "DingTalkActionExecutor":
    access_token_getter = None
    if settings.dingtalk_app_key and settings.dingtalk_app_secret:
        token_client = DingTalkAccessTokenClient(
            app_key=settings.dingtalk_app_key,
            app_secret=settings.dingtalk_app_secret,
            refresh_skew_seconds=settings.dingtalk_access_token_refresh_skew_seconds,
        )
        access_token_getter = token_client.get_access_token

    sender = DingTalkSender(
        robot_code=settings.dingtalk_robot_code,
        access_token_getter=access_token_getter,
    )
    media_client = (
        DingTalkMediaClient(access_token_getter=access_token_getter)
        if access_token_getter is not None
        else None
    )
    return DingTalkActionExecutor(
        sender=sender,
        media_client=media_client,
        settings=settings,
        dry_run=settings.dingtalk_action_dry_run,
    )


class DingTalkActionExecutor:
    def __init__(
        self,
        *,
        sender: Any | None = None,
        media_client: Any | None = None,
        settings: Settings | None = None,
        dry_run: bool = True,
    ) -> None:
        self.sender = sender or DingTalkSender()
        self.media_client = media_client
        self.settings = settings or get_settings()
        self.dry_run = dry_run

    def execute(
        self,
        actions: list[ActionDirective],
        state: dict[str, Any],
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for action in actions:
            try:
                results.append(self._execute_one(action, state))
            except Exception as exc:
                results.append(self._failed_action_result(action, exc))
        return results

    def _execute_one(self, action: ActionDirective, state: dict[str, Any]) -> dict[str, Any]:
        if self.dry_run or action.action == "NO_ACTION":
            return self._dry_run_result(action, state)
        if action.action == "SESSION_REPLY":
            session_webhook = state.get("session_webhook")
            if not session_webhook:
                return self._failed_action_result(
                    action,
                    ValueError("missing session webhook"),
                )
            return self.sender.send_by_session_webhook(
                session_webhook,
                message_type=action.message_type,
                content=action.content or "",
                title=action.title,
                at_user_ids=action.at_user_ids,
            )
        if action.action == "PRIVATE_REPLY":
            if not action.target_user_id:
                return self._failed_action_result(
                    action,
                    ValueError("missing private target user id"),
                )
            return self.sender.send_private_message(
                action.target_user_id or "",
                message_type=action.message_type,
                content=action.content,
                title=action.title,
            )
        if action.action == "GROUP_PUSH":
            if not action.target_conversation_id:
                return self._failed_action_result(
                    action,
                    ValueError("missing group target conversation id"),
                )
            return self.sender.send_group_message(
                action.target_conversation_id or "",
                message_type=action.message_type,
                content=action.content,
                title=action.title,
                at_user_ids=action.at_user_ids,
            )
        if action.action in {"SEND_FILE_TO_USER", "SEND_FILE_TO_GROUP"}:
            return self._send_file(action)
        return self._dry_run_result(action, state, reason="unsupported_action")

    def _send_file(self, action: ActionDirective) -> dict[str, Any]:
        if self.media_client is None:
            raise ValueError("media client is required for file actions")
        file_path = self._validate_file_action(action)
        media_id = self.media_client.upload_media(str(file_path))
        payload = {
            "message_type": "file",
            "media_id": media_id,
            "file_name": action.file_name or file_path.name,
            "file_type": action.file_type or file_path.suffix.lstrip("."),
        }
        if action.action == "SEND_FILE_TO_USER":
            return self.sender.send_private_message(action.target_user_id or "", **payload)
        return self.sender.send_group_message(action.target_conversation_id or "", **payload)

    @staticmethod
    def _failed_action_result(action: ActionDirective, exc: Exception) -> dict[str, Any]:
        return {
            "ok": False,
            "action": action.action,
            "message_type": action.message_type,
            "target_user_id": action.target_user_id,
            "target_conversation_id": action.target_conversation_id,
            "code": getattr(exc, "code", "ACTION_SEND_FAILED"),
            "message": getattr(exc, "message", str(exc)),
            "details": getattr(exc, "details", {}),
        }

    def _validate_file_action(self, action: ActionDirective) -> Path:
        if not action.file_path:
            raise ValueError("file_path is required")
        workspace = Path(self.settings.workspace_dir)
        try:
            file_path = ensure_child_path(workspace, Path(action.file_path))
        except ValueError as exc:
            raise ValueError("file must stay under workspace") from exc
        file_type = (action.file_type or file_path.suffix.lstrip(".")).lower()
        if file_type not in ALLOWED_FILE_TYPES:
            raise ValueError(f"file type is not allowed: {file_type}")
        return file_path

    def _dry_run_result(
        self,
        action: ActionDirective,
        state: dict[str, Any],
        *,
        reason: str | None = None,
    ) -> dict[str, Any]:
        return {
            "dry_run": True,
            "reason": reason,
            "action": action.action,
            "message_type": action.message_type,
            "target_user_id": action.target_user_id,
            "target_conversation_id": action.target_conversation_id,
            "content": action.content,
            "at_user_ids": action.at_user_ids,
            "thread_id": state.get("thread_id"),
        }
