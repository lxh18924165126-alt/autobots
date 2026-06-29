import json
from collections.abc import Callable
from typing import Any

import httpx

from app.dingtalk.errors import DingTalkApiError

PRIVATE_MESSAGE_URL = "https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend"
GROUP_MESSAGE_URL = "https://api.dingtalk.com/v1.0/robot/groupMessages/send"


class DingTalkSender:
    def __init__(
        self,
        *,
        robot_code: str = "",
        access_token_getter: Callable[[], str] | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.robot_code = robot_code
        self.access_token_getter = access_token_getter
        self.http_client = http_client or httpx.Client(timeout=30)

    def send_by_session_webhook(
        self,
        session_webhook: str,
        *,
        message_type: str,
        content: str,
        title: str | None = None,
        at_user_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        payload = self._webhook_payload(
            message_type=message_type,
            content=content,
            title=title,
            at_user_ids=at_user_ids or [],
        )
        response = self.http_client.post(session_webhook, json=payload)
        self._raise_for_api_error(response)
        return response.json()

    def send_private_message(
        self,
        user_id: str,
        *,
        message_type: str,
        content: str | None = None,
        title: str | None = None,
        media_id: str | None = None,
        file_name: str | None = None,
        file_type: str | None = None,
    ) -> dict[str, Any]:
        payload = {
            "robotCode": self.robot_code,
            "userIds": [user_id],
            **self._robot_message_payload(
                message_type=message_type,
                content=content,
                title=title,
                at_user_ids=[],
                media_id=media_id,
                file_name=file_name,
                file_type=file_type,
            ),
        }
        response = self.http_client.post(
            PRIVATE_MESSAGE_URL,
            headers=self._auth_headers(),
            json=payload,
        )
        self._raise_for_api_error(response)
        return response.json()

    def send_group_message(
        self,
        open_conversation_id: str,
        *,
        message_type: str,
        content: str | None = None,
        title: str | None = None,
        at_user_ids: list[str] | None = None,
        media_id: str | None = None,
        file_name: str | None = None,
        file_type: str | None = None,
    ) -> dict[str, Any]:
        if not open_conversation_id:
            raise DingTalkApiError(
                code="DINGTALK_OPEN_CONVERSATION_MISSING",
                message="缺少 openConversationId",
            )
        payload = {
            "openConversationId": open_conversation_id,
            "robotCode": self.robot_code,
            **self._robot_message_payload(
                message_type=message_type,
                content=content,
                title=title,
                at_user_ids=at_user_ids or [],
                media_id=media_id,
                file_name=file_name,
                file_type=file_type,
            ),
        }
        response = self.http_client.post(
            GROUP_MESSAGE_URL,
            headers=self._auth_headers(),
            json=payload,
        )
        self._raise_for_api_error(response)
        return response.json()

    @staticmethod
    def _webhook_payload(
        *,
        message_type: str,
        content: str,
        title: str | None,
        at_user_ids: list[str],
    ) -> dict[str, Any]:
        if message_type == "markdown":
            return {
                "msgtype": "markdown",
                "markdown": {"title": title or "消息", "text": content},
                "at": {"atUserIds": at_user_ids, "isAtAll": False},
            }
        return {
            "msgtype": "text",
            "text": {"content": content},
            "at": {"atUserIds": at_user_ids, "isAtAll": False},
        }

    @staticmethod
    def _robot_message_payload(
        *,
        message_type: str,
        content: str | None,
        title: str | None,
        at_user_ids: list[str],
        media_id: str | None,
        file_name: str | None,
        file_type: str | None,
    ) -> dict[str, str]:
        del at_user_ids
        if message_type == "markdown":
            return {
                "msgKey": "sampleMarkdown",
                "msgParam": json.dumps(
                    {"title": title or "消息", "text": content or ""},
                    ensure_ascii=False,
                ),
            }
        if message_type == "file":
            return {
                "msgKey": "sampleFile",
                "msgParam": json.dumps(
                    {
                        "mediaId": media_id,
                        "fileName": file_name,
                        "fileType": file_type,
                    },
                    ensure_ascii=False,
                ),
            }
        return {
            "msgKey": "sampleText",
            "msgParam": json.dumps({"content": content or ""}, ensure_ascii=False),
        }

    def _auth_headers(self) -> dict[str, str]:
        if self.access_token_getter is None:
            raise DingTalkApiError(
                code="DINGTALK_TOKEN_GETTER_MISSING",
                message="缺少 accessToken 获取器",
            )
        return {
            "x-acs-dingtalk-access-token": self.access_token_getter(),
            "Content-Type": "application/json",
        }

    @staticmethod
    def _raise_for_api_error(response: httpx.Response) -> None:
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DingTalkApiError(
                code="DINGTALK_API_ERROR",
                message="钉钉 API 请求失败",
                details={"status_code": exc.response.status_code},
            ) from exc

        try:
            payload = response.json()
        except ValueError:
            return

        errcode = payload.get("errcode")
        if errcode not in (None, 0):
            raise DingTalkApiError(
                code="DINGTALK_API_BUSINESS_ERROR",
                message="钉钉 API 业务错误",
                details={"errcode": errcode, "errmsg": payload.get("errmsg")},
            )

        code = payload.get("code")
        if code and str(code).lower() not in {"0", "ok", "success"}:
            raise DingTalkApiError(
                code="DINGTALK_API_BUSINESS_ERROR",
                message="钉钉 API 业务错误",
                details={
                    "code": code,
                    "message": payload.get("message"),
                    "request_id": payload.get("requestId") or payload.get("requestid"),
                },
            )
