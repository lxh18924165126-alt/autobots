import pytest

from app.llm.json_utils import LLMParseError
from app.llm.planner import LLMPlanner
from app.llm.prompts import SYSTEM_PROMPT

PLAN_JSON = """
{
  "intent": "run_tool",
  "confidence": 0.88,
  "user_message_summary": "查询系统状态",
  "tool_name": "system_status",
  "tool_args": {},
  "risk_level": "L0",
  "need_confirmation": false,
  "confirmation_text": null,
  "response_target": "current_session",
  "response_format": "markdown",
  "reply_text": null,
  "reasoning_summary": "用户要查询系统状态。"
}
""".strip()


class FakeChatClient:
    def __init__(self, responses: list[str]) -> None:
        self.responses = responses
        self.calls: list[dict[str, object]] = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def test_system_prompt_declares_safety_boundaries():
    assert "只能输出 JSON" in SYSTEM_PROMPT
    assert "不能执行工具" in SYSTEM_PROMPT
    assert "available_tools" in SYSTEM_PROMPT
    assert "intent=reject" in SYSTEM_PROMPT
    assert "无法匹配明确业务工具" in SYSTEM_PROMPT
    assert "small_talk_chat" in SYSTEM_PROMPT


def test_planner_builds_prompt_and_parses_plan_response():
    chat_client = FakeChatClient([f"<think>hidden</think>\n{PLAN_JSON}"])
    planner = LLMPlanner(chat_client)

    plan = planner.plan(
        text="查一下系统状态",
        available_tools=[{"name": "system_status", "risk_level": "L0"}],
    )

    assert plan.intent == "run_tool"
    assert plan.tool_name == "system_status"
    assert len(chat_client.calls) == 1
    assert chat_client.calls[0]["format_schema"]["title"] == "PlanResponse"
    assert "查一下系统状态" in chat_client.calls[0]["messages"][1]["content"]
    assert "system_status" in chat_client.calls[0]["messages"][1]["content"]
    assert "memory_context" in chat_client.calls[0]["messages"][1]["content"]


def test_planner_includes_memory_context_in_prompt():
    chat_client = FakeChatClient([PLAN_JSON])
    planner = LLMPlanner(chat_client)

    planner.plan(
        text="我刚才说了什么？",
        available_tools=[{"name": "small_talk_chat", "risk_level": "L0"}],
        memory_context={
            "short_term_turns": [
                {
                    "user_text": "我喜欢 Markdown",
                    "assistant_text": "已记录",
                    "tool_name": "small_talk_chat",
                }
            ],
            "long_term_memories": ["用户偏好 Markdown"],
        },
    )

    prompt = chat_client.calls[0]["messages"][1]["content"]
    assert "我喜欢 Markdown" in prompt
    assert "用户偏好 Markdown" in prompt


def test_planner_repairs_invalid_json_once():
    chat_client = FakeChatClient(["not json", PLAN_JSON])
    planner = LLMPlanner(chat_client)

    plan = planner.plan(text="查一下系统状态", available_tools=[])

    assert plan.intent == "run_tool"
    assert len(chat_client.calls) == 2
    assert "修复" in chat_client.calls[1]["messages"][1]["content"]


def test_planner_raises_parse_error_after_single_failed_repair():
    chat_client = FakeChatClient(["not json", "still not json"])
    planner = LLMPlanner(chat_client)

    with pytest.raises(LLMParseError) as exc_info:
        planner.plan(text="查一下系统状态", available_tools=[])

    assert exc_info.value.code == "LLM_PARSE_ERROR"
    assert len(chat_client.calls) == 2
