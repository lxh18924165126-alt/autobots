import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

def main() -> int:
    from app.agent.orchestrator import AgentOrchestrator
    from app.core.config import Settings
    from app.dingtalk.models import DingTalkIncomingMessage
    from app.llm.schemas import PlanResponse
    from app.tools.registry import ToolRegistry

    class MockPlanner:
        def plan(self, *, text, available_tools):
            return PlanResponse(
                intent="run_tool",
                confidence=0.95,
                user_message_summary="查询系统状态",
                tool_name="system_status",
                tool_args={},
                risk_level="L0",
                need_confirmation=False,
                response_target="current_session",
                response_format="markdown",
                reply_text=None,
                reasoning_summary="用户要查询系统状态。",
            )

    settings = Settings(_env_file=None)
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    orchestrator = AgentOrchestrator(
        settings=settings,
        tool_registry=registry,
        planner=MockPlanner(),
    )
    message = DingTalkIncomingMessage.model_validate(
        {
            "msgId": "smoke-langgraph-001",
            "conversationId": "example_conversation_id",
            "conversationType": "2",
            "senderStaffId": "example_userid",
            "isInAtList": True,
            "msgtype": "text",
            "text": {"content": "查一下系统状态"},
        }
    )
    state = orchestrator.invoke(message)
    assert state["tool_result"] is not None
    assert state["tool_result"].ok is True
    assert state["actions"]
    print("langgraph smoke test ok")
    print(
        {
            "thread_id": state["thread_id"],
            "final_reply": state["final_reply"],
            "action": state["actions"][0].action,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
