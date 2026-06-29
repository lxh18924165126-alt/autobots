import httpx
from fastapi import APIRouter, Header, HTTPException, Request

from app.core.config import get_settings
from app.dingtalk.contact import DingTalkContactClient
from app.dingtalk.token import DingTalkAccessTokenClient

router = APIRouter(prefix="/contacts")


@router.get("/users")
def list_contact_users(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, object]:
    settings = get_settings()
    if not settings.contacts_api_enabled:
        raise HTTPException(status_code=404, detail="contacts api disabled")
    expected = f"Bearer {settings.contacts_api_token}"
    if not settings.contacts_api_token or authorization != expected:
        raise HTTPException(status_code=401, detail="invalid contacts token")
    if not settings.dingtalk_app_key or not settings.dingtalk_app_secret:
        raise HTTPException(status_code=503, detail="dingtalk app credentials missing")

    contact_client = _get_contact_client(request)
    users = contact_client.list_enterprise_users()
    return {
        "total": len(users),
        "users": [
            {
                "name": user.name,
                "userId": user.user_id,
            }
            for user in users
        ],
    }


def _get_contact_client(request: Request) -> DingTalkContactClient:
    settings = get_settings()
    cache_key = (
        settings.dingtalk_app_key,
        settings.dingtalk_app_secret,
        settings.dingtalk_access_token_refresh_skew_seconds,
    )
    cached_key = getattr(request.app.state, "contacts_client_cache_key", None)
    cached_client = getattr(request.app.state, "contacts_client", None)
    if cached_key == cache_key and cached_client is not None:
        return cached_client

    http_client = httpx.Client(timeout=30)
    token_client = DingTalkAccessTokenClient(
        app_key=settings.dingtalk_app_key,
        app_secret=settings.dingtalk_app_secret,
        refresh_skew_seconds=settings.dingtalk_access_token_refresh_skew_seconds,
        http_client=http_client,
    )
    contact_client = DingTalkContactClient(
        enterprise_access_token_getter=token_client.get_access_token,
        http_client=http_client,
    )
    request.app.state.contacts_client_cache_key = cache_key
    request.app.state.contacts_client = contact_client
    return contact_client
