import json
import re
from typing import Any

from pydantic import ValidationError

from app.core.errors import BotError
from app.llm.schemas import PlanResponse

THINKING_TAG_PATTERN = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


class LLMParseError(BotError):
    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code="LLM_PARSE_ERROR", message=message, details=details)


def strip_thinking_tags(text: str) -> str:
    return THINKING_TAG_PATTERN.sub("", text).strip()


def extract_json_object(text: str) -> str:
    cleaned = strip_thinking_tags(text)
    start = cleaned.find("{")
    if start < 0:
        raise LLMParseError("LLM 输出中未找到 JSON 对象")

    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(cleaned)):
        char = cleaned[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return cleaned[start : index + 1].strip()

    raise LLMParseError("LLM 输出中的 JSON 对象不完整")


def parse_json_object(text: str) -> dict[str, Any]:
    json_text = extract_json_object(text)
    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise LLMParseError(
            "LLM 输出不是合法 JSON",
            details={"line": exc.lineno, "column": exc.colno},
        ) from exc
    if not isinstance(payload, dict):
        raise LLMParseError("LLM 输出 JSON 必须是对象")
    return payload


def parse_plan_response_text(text: str) -> PlanResponse:
    payload = parse_json_object(text)
    try:
        return PlanResponse.model_validate(payload)
    except ValidationError as exc:
        raise LLMParseError(
            "LLM 输出不符合 PlanResponse schema",
            details={"errors": exc.errors()},
        ) from exc
