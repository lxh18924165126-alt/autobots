from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings
from app.dingtalk.errors import DingTalkApiError
from app.dingtalk.models import DingTalkMessageAttachment
from app.dingtalk.token import DingTalkAccessTokenClient

MESSAGE_FILE_DOWNLOAD_URL = "https://api.dingtalk.com/v1.0/robot/messageFiles/download"


@dataclass(frozen=True)
class DownloadedDingTalkAttachment:
    file_name: str
    content: bytes
    content_type: str | None = None


class DingTalkMessageFileDownloader:
    def __init__(
        self,
        *,
        robot_code: str,
        access_token_getter,
        http_client: Any | None = None,
    ) -> None:
        self.robot_code = robot_code
        self.access_token_getter = access_token_getter
        self.http_client = http_client or httpx.Client(timeout=60)

    def download_attachment(
        self,
        attachment: DingTalkMessageAttachment | dict[str, Any],
    ) -> DownloadedDingTalkAttachment:
        attachment_data = _attachment_dict(attachment)
        download_code = str(attachment_data.get("download_code") or "")
        if not download_code:
            raise DingTalkApiError(
                code="DINGTALK_ATTACHMENT_DOWNLOAD_CODE_MISSING",
                message="钉钉图片缺少下载凭证",
            )
        download_url = self._get_download_url(download_code)
        response = self.http_client.get(download_url)
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DingTalkApiError(
                code="DINGTALK_ATTACHMENT_CONTENT_DOWNLOAD_FAILED",
                message="钉钉图片内容下载失败",
                details={"status_code": exc.response.status_code},
            ) from exc
        file_name = str(attachment_data.get("file_name") or "dingtalk-image.jpg")
        content_type = response.headers.get("content-type") or attachment_data.get("content_type")
        return DownloadedDingTalkAttachment(
            file_name=file_name,
            content=response.content,
            content_type=str(content_type) if content_type else None,
        )

    def _get_download_url(self, download_code: str) -> str:
        response = self.http_client.post(
            MESSAGE_FILE_DOWNLOAD_URL,
            headers={
                "x-acs-dingtalk-access-token": self.access_token_getter(),
                "Content-Type": "application/json",
            },
            json={"downloadCode": download_code, "robotCode": self.robot_code},
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DingTalkApiError(
                code="DINGTALK_ATTACHMENT_DOWNLOAD_URL_FAILED",
                message="钉钉图片下载地址获取失败",
                details={"status_code": exc.response.status_code},
            ) from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise DingTalkApiError(
                code="DINGTALK_ATTACHMENT_DOWNLOAD_URL_INVALID",
                message="钉钉图片下载地址响应无效",
            ) from exc
        code = payload.get("code") or payload.get("errcode")
        if code and str(code).lower() not in {"0", "ok", "success"}:
            raise DingTalkApiError(
                code="DINGTALK_ATTACHMENT_DOWNLOAD_URL_BUSINESS_ERROR",
                message="钉钉图片下载地址业务错误",
                details={
                    "code": code,
                    "message": payload.get("message") or payload.get("errmsg"),
                },
            )
        data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
        download_url = data.get("downloadUrl") or data.get("download_url")
        if not download_url:
            raise DingTalkApiError(
                code="DINGTALK_ATTACHMENT_DOWNLOAD_URL_MISSING",
                message="钉钉图片下载地址缺失",
            )
        return str(download_url)


def build_dingtalk_message_file_downloader(settings: Settings) -> DingTalkMessageFileDownloader:
    token_client = DingTalkAccessTokenClient(
        app_key=settings.dingtalk_app_key,
        app_secret=settings.dingtalk_app_secret,
        refresh_skew_seconds=settings.dingtalk_access_token_refresh_skew_seconds,
    )
    return DingTalkMessageFileDownloader(
        robot_code=settings.dingtalk_robot_code,
        access_token_getter=token_client.get_access_token,
    )


def _attachment_dict(attachment: DingTalkMessageAttachment | dict[str, Any]) -> dict[str, Any]:
    if isinstance(attachment, DingTalkMessageAttachment):
        return attachment.model_dump()
    return attachment
