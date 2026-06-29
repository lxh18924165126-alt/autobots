from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from app.agent.orchestrator import AgentOrchestrator
from app.core.config import get_settings
from app.dingtalk.models import DingTalkIncomingMessage

router = APIRouter(prefix="/debug")


class DebugPlanRequest(BaseModel):
    message: str
    sender_staff_id: str | None = None
    conversation_id: str | None = None


class DebugLangGraphRequest(BaseModel):
    message: str
    sender_staff_id: str
    conversation_id: str
    conversation_type: str = "2"
    is_in_at_list: bool = True


class DebugRunToolRequest(BaseModel):
    tool_name: str
    tool_args: dict[str, Any] = {}


def verify_debug_token(x_debug_token: str | None = Header(default=None)) -> None:
    settings = get_settings()
    if not settings.security_allow_debug_routes:
        raise HTTPException(status_code=404, detail="debug routes disabled")
    if x_debug_token != settings.debug_token:
        raise HTTPException(status_code=401, detail="invalid debug token")


@router.get("/status")
async def debug_status(_access: None = Depends(verify_debug_token)) -> dict[str, str]:
    return {"status": "not_implemented", "milestone": "M2"}


@router.post("/plan")
async def debug_plan(
    _payload: DebugPlanRequest,
    _access: None = Depends(verify_debug_token),
) -> dict[str, object]:
    return {
        "ok": True,
        "status": "not_implemented",
        "milestone": "M3",
        "executes_tool": False,
    }


@router.post("/langgraph")
async def debug_langgraph(
    payload: DebugLangGraphRequest,
    _access: None = Depends(verify_debug_token),
) -> dict[str, object]:
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": f"debug-{payload.sender_staff_id}-{payload.conversation_id}",
            "conversationId": payload.conversation_id,
            "conversationType": payload.conversation_type,
            "senderStaffId": payload.sender_staff_id,
            "isInAtList": payload.is_in_at_list,
            "msgtype": "text",
            "text": {"content": payload.message},
        }
    )
    return {
        "ok": True,
        "message": message.raw_payload(),
        "workflow": AgentOrchestrator().invoke(message),
    }


@router.post("/run-tool")
async def debug_run_tool(
    _payload: DebugRunToolRequest,
    _access: None = Depends(verify_debug_token),
) -> dict[str, object]:
    return {
        "ok": True,
        "status": "not_implemented",
        "milestone": "M4",
        "policy_guard_required": True,
    }
