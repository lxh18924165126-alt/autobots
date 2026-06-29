import json
from datetime import datetime, timezone

from fastapi import APIRouter, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.activation.hmac import verify_hmac_headers
from app.activation.service import ActivationApprovalResultService
from app.core.config import get_settings
from app.dingtalk.actions import build_dingtalk_action_executor
from app.storage.db import get_engine, init_database
from app.storage.repositories import ActivationCallbackNonceRepository

router = APIRouter(prefix="/activation-code")


@router.post("/approval-result")
async def activation_approval_result(request: Request) -> JSONResponse:
    settings = get_settings()
    body = await request.body()
    verification = verify_hmac_headers(
        method=request.method,
        path=request.url.path,
        body=body,
        headers=request.headers,
        expected_key_id=settings.activation_callback_hmac_key_id,
        secret=settings.activation_callback_hmac_secret,
        window_seconds=settings.activation_hmac_time_window_seconds,
    )
    if not verification.ok:
        return JSONResponse(
            status_code=401,
            content={"ok": False, "reason": "invalid_hmac", "details": verification.reason},
        )

    init_database(settings)
    engine = get_engine(settings.database_url)
    with ActivationCallbackNonceRepository.session_scope(engine) as session:
        nonce_recorded = ActivationCallbackNonceRepository(session).record_nonce(
            verification.key_id or "",
            verification.nonce or "",
            seen_at=datetime.now(timezone.utc),
        )
    if not nonce_recorded:
        return JSONResponse(
            status_code=409,
            content={"ok": False, "reason": "nonce_replayed"},
        )

    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError:
        return JSONResponse(status_code=400, content={"ok": False, "reason": "invalid_json"})

    action_executor = getattr(request.app.state, "activation_action_executor", None)
    if action_executor is None:
        action_executor = build_dingtalk_action_executor(settings)
    status_code, result = ActivationApprovalResultService(
        settings,
        todo_client=getattr(request.app.state, "activation_todo_client", None),
        enterprise_access_token_getter=getattr(
            request.app.state,
            "activation_enterprise_access_token_getter",
            None,
        ),
    ).handle(
        payload,
        action_executor,
    )
    return JSONResponse(status_code=status_code, content=jsonable_encoder(result))
