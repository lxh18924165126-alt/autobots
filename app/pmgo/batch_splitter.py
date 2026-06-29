import json
import re
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from app.llm.client import LLMChatClient
from app.llm.json_utils import LLMParseError, parse_json_object

ITEM_PREFIX_PATTERN = re.compile(
    r"^\s*(?:[-*•]+|\d+[\.、)]|[（(]\d+[）)]|[一二三四五六七八九十]+[、.])\s*"
)


class PmgoBatchSplitItem(BaseModel):
    title: str = Field(min_length=1)
    description: str = ""


class PmgoBatchSplitPayload(BaseModel):
    items: list[PmgoBatchSplitItem] = Field(default_factory=list)


@dataclass
class PmgoBatchTaskSplitter:
    chat_client: LLMChatClient

    def split(self, text: str) -> list[dict[str, str]]:
        try:
            return self._split_with_llm(text)
        except Exception:
            return split_batch_text_fallback(text)

    def _split_with_llm(self, text: str) -> list[dict[str, str]]:
        raw_output = self.chat_client.chat(
            messages=[
                {
                    "role": "system",
                    "content": (
                        "你是 PMGO 需求拆分助手。只输出 JSON，格式为 "
                        '{"items":[{"title":"任务标题","description":"原文说明"}]}。'
                        "不要编造原文没有的需求；标题要短，适合作为任务标题。"
                    ),
                },
                {"role": "user", "content": text},
            ],
            format_schema=PmgoBatchSplitPayload.model_json_schema(),
        )
        try:
            payload = parse_json_object(raw_output)
            parsed = PmgoBatchSplitPayload.model_validate(payload)
        except (LLMParseError, ValidationError, json.JSONDecodeError) as exc:
            raise ValueError("invalid pmgo batch split output") from exc
        return [_item_to_dict(item.model_dump()) for item in parsed.items if item.title.strip()]


def split_batch_text_fallback(text: str) -> list[dict[str, str]]:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    items: list[dict[str, str]] = []
    for line in lines:
        cleaned = ITEM_PREFIX_PATTERN.sub("", line).strip()
        cleaned = _strip_batch_intro(cleaned)
        if not cleaned or _is_intro_only(cleaned):
            continue
        items.append(_item_to_dict({"title": cleaned, "description": cleaned}))
    if items:
        return items
    cleaned_text = _strip_batch_intro((text or "").strip())
    if not cleaned_text:
        return []
    return [_item_to_dict({"title": cleaned_text, "description": cleaned_text})]


def _strip_batch_intro(text: str) -> str:
    return re.sub(r"^[@\S]+\s*", "", text, count=1).strip() if text.startswith("@") else text


def _is_intro_only(text: str) -> bool:
    return bool(
        re.fullmatch(
            r"(请)?(帮我)?(批量)?(拆分|创建|新增|提交|登记).{0,8}(任务|需求|工作项)[:：]?",
            text,
        )
    )


def _item_to_dict(item: dict[str, Any]) -> dict[str, str]:
    title = _normalize_title(str(item.get("title") or ""))
    description = str(item.get("description") or title).strip()
    return {"title": title, "description": description or title}


def _normalize_title(value: str) -> str:
    title = ITEM_PREFIX_PATTERN.sub("", value).strip()
    title = re.sub(r"\s+", " ", title)
    return title[:120]
