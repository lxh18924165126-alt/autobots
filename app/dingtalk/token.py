import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from app.dingtalk.errors import DingTalkError

ACCESS_TOKEN_URL = "https://api.dingtalk.com/v1.0/oauth2/accessToken"


@dataclass
class AccessTokenCacheEntry:
    token: str
    expires_at: float


class DingTalkAccessTokenClient:
    def __init__(
        self,
        *,
        app_key: str,
        app_secret: str,
        refresh_skew_seconds: int = 300,
        http_client: httpx.Client | None = None,
        now: Callable[[], float] | None = None,
    ) -> None:
        self.app_key = app_key
        self.app_secret = app_secret
        self.refresh_skew_seconds = refresh_skew_seconds
        self.http_client = http_client or httpx.Client(timeout=30)
        self.now = now or time.time
        self._cache: AccessTokenCacheEntry | None = None

    def get_access_token(self) -> str:
        token_is_fresh = (
            self._cache is not None
            and self.now() < self._cache.expires_at - self.refresh_skew_seconds
        )
        if token_is_fresh:
            return self._cache.token
        return self._refresh_access_token()

    def _refresh_access_token(self) -> str:
        response = self.http_client.post(
            ACCESS_TOKEN_URL,
            json={"appKey": self.app_key, "appSecret": self.app_secret},
        )
        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise DingTalkError(
                code="DINGTALK_TOKEN_HTTP_ERROR",
                message="获取钉钉 accessToken 失败",
                details={"status_code": exc.response.status_code},
            ) from exc

        payload = response.json()
        token = payload.get("accessToken")
        expire_in = payload.get("expireIn")
        if not token or not isinstance(expire_in, int | float):
            raise DingTalkError(
                code="DINGTALK_TOKEN_PAYLOAD_ERROR",
                message="钉钉 accessToken 响应格式异常",
            )

        self._cache = AccessTokenCacheEntry(
            token=token,
            expires_at=self.now() + float(expire_in),
        )
        return token
