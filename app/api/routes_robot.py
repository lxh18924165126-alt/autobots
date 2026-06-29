from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

from app.api.routes_dingtalk import handle_callback_request

router = APIRouter(prefix="/robot")
proxy_router = APIRouter()


@router.get("")
@router.get("/")
def robot_root() -> dict[str, object]:
    return {
        "ok": True,
        "service": "dingtalk-local-llm-agent-bot",
        "receive_path": "/robot/chat",
    }


def robot_chat_probe() -> dict[str, object]:
    return {
        "ok": True,
        "method": "GET",
        "receive_path": "/robot/chat",
        "post_required_for_messages": True,
    }


@router.get("/chat")
def robot_chat_get() -> dict[str, object]:
    return robot_chat_probe()


@router.post("/chat")
async def robot_chat(
    request: Request,
    timestamp: str | None = Header(default=None),
    sign: str | None = Header(default=None),
) -> JSONResponse:
    return await handle_callback_request(request, timestamp, sign)


@proxy_router.get("/chat")
def robot_chat_proxy_alias_get() -> dict[str, object]:
    return robot_chat_probe()


@proxy_router.post("/chat")
async def robot_chat_proxy_alias(
    request: Request,
    timestamp: str | None = Header(default=None),
    sign: str | None = Header(default=None),
) -> JSONResponse:
    return await handle_callback_request(request, timestamp, sign)
