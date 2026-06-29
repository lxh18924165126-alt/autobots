import pytest
from pydantic import ValidationError

from app.agent.state import AgentState
from app.dingtalk.models import DingTalkIncomingMessage
from app.llm.schemas import PlanResponse
from app.policy.models import PolicyDecision
from app.tools.schemas import ActionDirective, GeneratedFile, ToolResult


def test_plan_response_validates_required_contract():
    plan = PlanResponse.model_validate(
        {
            "intent": "run_tool",
            "confidence": 0.8,
            "user_message_summary": "查询系统状态",
            "tool_name": "system_status",
            "tool_args": {},
            "risk_level": "L0",
            "need_confirmation": False,
            "confirmation_text": None,
            "response_target": "current_session",
            "response_format": "markdown",
            "reply_text": None,
            "reasoning_summary": "用户要查询状态。",
        }
    )

    assert plan.intent == "run_tool"
    assert plan.confidence == 0.8
    assert plan.tool_args == {}


def test_plan_response_rejects_invalid_confidence_and_intent():
    with pytest.raises(ValidationError):
        PlanResponse.model_validate(
            {
                "intent": "execute_shell",
                "confidence": 1.5,
                "user_message_summary": "bad",
                "tool_args": {},
                "risk_level": "L0",
                "need_confirmation": False,
                "response_target": "current_session",
                "response_format": "text",
                "reasoning_summary": "bad",
            }
        )


def test_tool_result_and_action_directive_defaults_are_safe():
    action = ActionDirective(action="NO_ACTION", message_type="text")
    result = ToolResult(ok=True, tool_name="system_status", message="ok")

    assert action.at_user_ids == []
    assert action.metadata == {}
    assert result.data == {}
    assert result.files == []
    assert result.suggested_actions == []


def test_policy_decision_schema():
    decision = PolicyDecision(
        allowed=False,
        reason="工具未启用",
        require_confirmation=False,
        denied_code="TOOL_DISABLED",
        sanitized_tool_args={},
    )

    assert decision.allowed is False
    assert decision.denied_code == "TOOL_DISABLED"


def test_agent_state_typed_dict_contains_required_keys():
    required_keys = {
        "message",
        "user_id",
        "conversation_id",
        "conversation_type",
        "thread_id",
        "text",
        "available_tools",
        "plan",
        "policy_decision",
        "tool_result",
        "actions",
        "final_reply",
        "error_code",
        "error_message",
        "task_no",
        "need_confirmation",
        "audit_events",
    }

    assert required_keys.issubset(AgentState.__annotations__)


def test_dingtalk_message_keeps_raw_payload_and_rejects_invalid_conversation_type():
    payload = {
        "msgId": "msg-1",
        "conversationId": "cid-1",
        "conversationType": "2",
        "senderStaffId": "user-1",
        "isInAtList": True,
        "msgtype": "text",
        "text": {"content": "查一下系统状态"},
    }

    message = DingTalkIncomingMessage.model_validate(payload)

    assert message.raw == payload
    assert message.text_content == "查一下系统状态"

    with pytest.raises(ValidationError):
        DingTalkIncomingMessage.model_validate({**payload, "conversationType": "3"})


def test_generated_file_schema():
    generated = GeneratedFile(path="workspace/report.txt", file_name="report.txt", file_type="txt")

    assert generated.path == "workspace/report.txt"
