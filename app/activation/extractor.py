import json
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.llm.client import LLMChatClient
from app.llm.json_utils import LLMParseError, parse_json_object


class ActivationApplicationExtraction(BaseModel):
    applicant: str = ""
    project_name: str | None = None
    reason: str | None = None
    quantity: int | None = Field(default=None)
    applied_at: str | None = None


class ActivationExtractionError(RuntimeError):
    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ActivationApplicationExtractor:
    def __init__(self, chat_client: LLMChatClient) -> None:
        self.chat_client = chat_client

    def extract(
        self,
        *,
        text: str,
        applicant: str,
        allowed_projects: list[str],
        hints: dict[str, Any] | None = None,
    ) -> ActivationApplicationExtraction:
        schema = ActivationApplicationExtraction.model_json_schema()
        messages = _build_extract_messages(
            text=text,
            applicant=applicant,
            allowed_projects=allowed_projects,
            hints=hints or {},
        )
        raw_output = self.chat_client.chat(messages=messages, format_schema=schema)
        try:
            return _parse_extraction(raw_output)
        except ActivationExtractionError as first_error:
            repaired_output = self.chat_client.chat(
                messages=_build_repair_messages(
                    original_output=raw_output,
                    error_message=first_error.message,
                    schema=schema,
                ),
                format_schema=schema,
            )
            return _parse_extraction(repaired_output)


def _parse_extraction(text: str) -> ActivationApplicationExtraction:
    try:
        payload = parse_json_object(text)
        return ActivationApplicationExtraction.model_validate(payload)
    except (LLMParseError, ValidationError) as exc:
        details: dict[str, Any] = {}
        if isinstance(exc, ValidationError):
            details["errors"] = exc.errors()
        raise ActivationExtractionError(
            "激活码申请抽取结果不是合法 schema",
            details=details,
        ) from exc


def _build_extract_messages(
    *,
    text: str,
    applicant: str,
    allowed_projects: list[str],
    hints: dict[str, Any],
) -> list[dict[str, str]]:
    system_prompt = (
        "你是企业内部激活码申请信息抽取器。只输出 JSON，不要输出解释。"
        "project_name 必须从 allowed_projects 中选择完整项目名，不能输出“全部”。"
        "如果无法确定项目或理由，字段置为 null。quantity 缺失时置为 null，不要臆测。"
    )
    user_context = {
        "applicant": applicant,
        "allowed_projects": allowed_projects,
        "user_text": text,
        "hints": hints,
        "schema": ActivationApplicationExtraction.model_json_schema(),
    }
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": json.dumps(user_context, ensure_ascii=False)},
    ]


def _build_repair_messages(
    *,
    original_output: str,
    error_message: str,
    schema: dict[str, Any],
) -> list[dict[str, str]]:
    context = {
        "instruction": "请修复上一条输出，只返回符合 schema 的 JSON 对象。",
        "error": error_message,
        "schema": schema,
        "original_output": original_output,
    }
    return [
        {"role": "system", "content": "你只输出 JSON，不要输出解释文本。"},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
