from typing import Any

from app.llm.client import LLMChatClient
from app.llm.json_utils import LLMParseError, parse_plan_response_text
from app.llm.prompts import build_planning_messages, build_repair_messages
from app.llm.schemas import PlanResponse


class LLMPlanner:
    def __init__(self, chat_client: LLMChatClient) -> None:
        self.chat_client = chat_client

    def plan(
        self,
        *,
        text: str,
        available_tools: list[dict[str, Any]],
        memory_context: Any | None = None,
    ) -> PlanResponse:
        schema = PlanResponse.model_json_schema()
        raw_output = self.chat_client.chat(
            messages=build_planning_messages(
                text=text,
                available_tools=available_tools,
                memory_context=memory_context,
            ),
            format_schema=schema,
        )
        try:
            return parse_plan_response_text(raw_output)
        except LLMParseError as first_error:
            repaired_output = self.chat_client.chat(
                messages=build_repair_messages(
                    original_output=raw_output,
                    error_message=first_error.message,
                ),
                format_schema=schema,
            )
            return parse_plan_response_text(repaired_output)
