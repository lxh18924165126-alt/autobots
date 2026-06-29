from dataclasses import dataclass

import httpx

from app.dingtalk.errors import DingTalkApiError

USER_ACCESS_TOKEN_URL = "https://api.dingtalk.com/v1.0/oauth2/userAccessToken"


@dataclass(frozen=True)
class DingTalkUserToken:
    access_token: str
    refresh_token: str
    expire_in: int
    refresh_expire_in: int | None = None
    corp_id: str | None = None


class DingTalkUserAccessTokenClient:
    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.http_client = http_client or httpx.Client(timeout=30)

    def exchange_auth_code(self, auth_code: str) -> DingTalkUserToken:
        return self._request_token(
            {
                "clientId": self.client_id,
                "clientSecret": self.client_secret,
                "code": auth_code,
                "refreshToken": "",
                "grantType": "authorization_code",
            }
        )

    def refresh_user_token(self, refresh_token: str) -> DingTalkUserToken:
        return self._request_token(
            {
                "clientId": self.client_id,
                "clientSecret": self.client_secret,
                "code": "",
                "refreshToken": refresh_token,
                "grantType": "refresh_token",
            }
        )

    def _request_token(self, payload: dict[str, str]) -> DingTalkUserToken:
        response = self.http_client.post(USER_ACCESS_TOKEN_URL, json=payload)
        data = _raise_for_api_error(response)
        access_token = data.get("accessToken")
        refresh_token = data.get("refreshToken")
        expire_in = data.get("expireIn")
        if not access_token or not refresh_token or not isinstance(expire_in, int | float):
            raise DingTalkApiError(
                code="DINGTALK_TOKEN_PAYLOAD_ERROR",
                message="钉钉用户 token 响应格式异常",
            )
        refresh_expire_in = data.get("refreshExpireIn")
        return DingTalkUserToken(
            access_token=str(access_token),
            refresh_token=str(refresh_token),
            expire_in=int(expire_in),
            refresh_expire_in=(
                int(refresh_expire_in) if isinstance(refresh_expire_in, int | float) else None
            ),
            corp_id=data.get("corpId"),
        )


def _raise_for_api_error(response: httpx.Response) -> dict:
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
        return {}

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
    return payload
