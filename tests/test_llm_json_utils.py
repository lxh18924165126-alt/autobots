import pytest

from app.llm.json_utils import (
    LLMParseError,
    extract_json_object,
    parse_plan_response_text,
    strip_thinking_tags,
)

PLAN_JSON = """
{
  "intent": "chat",
  "confidence": 0.9,
  "user_message_summary": "问候",
  "tool_name": null,
  "tool_args": {},
  "risk_level": "L0",
  "need_confirmation": false,
  "confirmation_text": null,
  "response_target": "current_session",
  "response_format": "text",
  "reply_text": "你好",
  "reasoning_summary": "普通问候。"
}
"""


def test_strip_thinking_tags_removes_deepseek_reasoning_blocks():
    text = "<think>long hidden reasoning</think>\n" + PLAN_JSON

    assert strip_thinking_tags(text).strip() == PLAN_JSON.strip()


def test_extract_json_object_handles_prefix_suffix_and_code_fence():
    text = f"模型输出如下：\n```json\n{PLAN_JSON}\n```\n请查收"

    assert extract_json_object(text) == PLAN_JSON.strip()


def test_parse_plan_response_text_returns_schema_instance():
    plan = parse_plan_response_text(f"<think>hidden</think>\n{PLAN_JSON}")

    assert plan.intent == "chat"
    assert plan.reply_text == "你好"


def test_extract_json_object_raises_for_missing_object():
    with pytest.raises(LLMParseError) as exc_info:
        extract_json_object("没有 JSON")

    assert exc_info.value.code == "LLM_PARSE_ERROR"


def test_parse_plan_response_text_raises_for_invalid_schema():
    with pytest.raises(LLMParseError):
        parse_plan_response_text('{"intent": "chat"}')
