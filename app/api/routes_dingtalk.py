from typing import Any

from fastapi import APIRouter, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.time_utils import unix_millis
from app.dingtalk.receiver import process_callback
from app.dingtalk.signature import verify_callback_signature

router = APIRouter(prefix="/dingtalk")


async def handle_callback_request(
    request: Request,
    timestamp: str | None = Header(default=None),
    sign: str | None = Header(default=None),
) -> JSONResponse:
    settings = get_settings()
    if settings.dingtalk_verify_callback_signature:
        if not timestamp or not sign or not settings.dingtalk_app_secret:
            return JSONResponse(
                status_code=403,
                content={"ok": False, "reason": "invalid_signature"},
            )
        if not verify_callback_signature(
            timestamp=timestamp,
            sign=sign,
            app_secret=settings.dingtalk_app_secret,
            now_millis=unix_millis(),
        ):
            return JSONResponse(
                status_code=403,
                content={"ok": False, "reason": "invalid_signature"},
            )

    try:
        payload: dict[str, Any] = await request.json()
        result = process_callback(payload, settings)
    except Exception as exc:
        result = {"ok": False, "reason": "callback_error", "message": str(exc)}
    return JSONResponse(status_code=200, content=jsonable_encoder(result))


@router.post("/callback")
async def dingtalk_callback(
    request: Request,
    timestamp: str | None = Header(default=None),
    sign: str | None = Header(default=None),
) -> JSONResponse:
    return await handle_callback_request(request, timestamp, sign)
