from pathlib import Path
from typing import Any

import httpx

from app.dingtalk.errors import DingTalkApiError

MEDIA_UPLOAD_URL = "https://oapi.dingtalk.com/media/upload"


class DingTalkMediaClient:
    def __init__(
        self,
        *,
        access_token_getter,
        http_client: Any | None = None,
    ) -> None:
        self.access_token_getter = access_token_getter
        self.http_client = http_client or httpx.Client(timeout=60)

    def upload_media(self, file_path: str, *, media_type: str = "file") -> str:
        path = Path(file_path)
        with path.open("rb") as file_handle:
            response = self.http_client.post(
                MEDIA_UPLOAD_URL,
                params={"access_token": self.access_token_getter()},
                data={"type": media_type},
                files={"media": (path.name, file_handle)},
            )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DingTalkApiError(
                code="DINGTALK_MEDIA_UPLOAD_ERROR",
                message="钉钉媒体上传失败",
                details={"status_code": exc.response.status_code},
            ) from exc
        payload = response.json()
        errcode = payload.get("errcode")
        if errcode not in (None, 0):
            raise DingTalkApiError(
                code="DINGTALK_MEDIA_UPLOAD_BUSINESS_ERROR",
                message="钉钉媒体上传业务错误",
                details={"errcode": errcode, "errmsg": payload.get("errmsg")},
            )
        media_id = payload.get("media_id") or payload.get("mediaId")
        if not media_id:
            raise DingTalkApiError(
                code="DINGTALK_MEDIA_ID_MISSING",
                message="钉钉媒体上传响应缺少 media_id",
            )
        return str(media_id)
