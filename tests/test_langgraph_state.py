from pathlib import Path

from app.agent.orchestrator import AgentOrchestrator
from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.tools.registry import ToolRegistry


def _message(**overrides):
    payload = {
        "msgId": "msg-1",
        "conversationId": "cid-1",
        "conversationType": "2",
        "conversationTitle": "研发效能平台项目群",
        "senderStaffId": "user-1",
        "isInAtList": True,
        "msgtype": "text",
        "text": {"content": "@机器人 查一下系统状态"},
    }
    payload.update(overrides)
    return DingTalkIncomingMessage.model_validate(payload)


def test_build_thread_id_for_group_and_private_chat():
    orchestrator = AgentOrchestrator()

    assert orchestrator.build_thread_id(_message()) == "cid-1:user-1"
    assert orchestrator.build_thread_id(
        _message(conversationType="1", conversationId="private-cid")
    ) == "user-1"
    assert orchestrator.build_thread_id(_message(senderStaffId=None)) == "cid-1:anonymous"


def test_build_initial_state_contains_prompt_tools_without_command_template(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    orchestrator = AgentOrchestrator(tool_registry=registry)

    state = orchestrator.build_initial_state(_message())

    assert state["user_id"] == "user-1"
    assert state["conversation_id"] == "cid-1"
    assert state["conversation_title"] == "研发效能平台项目群"
    assert state["thread_id"] == "cid-1:user-1"
    assert state["text"] == "@机器人 查一下系统状态"
    assert state["plan"] is None
    assert state["policy_decision"] is None
    assert state["actions"] == []
    assert state["audit_events"] == []
    assert all("command_template" not in tool for tool in state["available_tools"])
