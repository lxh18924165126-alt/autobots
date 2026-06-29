import json
import re
from typing import Any

from app.core.config import Settings
from app.llm.ollama_client import OllamaClient
from app.tools.schemas import ToolResult

SMALL_TALK_SYSTEM_PROMPT = """
你是钉钉本地 LLM Agent 机器人的闲聊小模型。
你只负责轻量闲聊、问候、简单解释和日常对话。
不要执行工具，不要承诺已经完成系统操作、文件发送、服务重启或配置修改。
如果用户提出需要工具、运维动作、文件发送或敏感信息的请求，请简短说明需要重新明确操作指令。
回复使用简体中文，语气自然、克制，控制在 200 字以内。
""".strip()

SKILL_INTRO_SYSTEM_PROMPT = """
你是钉钉本地 LLM Agent 机器人的工具和技能介绍员。
你只根据用户当前可用的工具摘要介绍能力，不要编造不存在的工具。
不要介绍闲聊工具或暗示自己具备闲聊能力。
不要暴露内部命令模板、路径、密钥、token、webhook 或配置细节。
回复使用简体中文，简洁分组，说明用户可以怎样向机器人提问。
控制在 300 字以内。
""".strip()


def small_talk_chat(
    args: dict[str, Any],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    message = str(args.get("message") or "").strip()
    if not message:
        message = "你好"

    chat_client = context.get("chat_client")
    if chat_client is None:
        chat_client = OllamaClient(
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            fallback_model=settings.ollama_model,
            timeout_seconds=settings.ollama_chat_timeout_seconds,
            temperature=settings.ollama_chat_temperature,
        )

    user_payload: str | dict[str, Any] = message[:4000]
    memory_context = _safe_memory_context(context.get("memory_context", {}))
    if memory_context:
        user_payload = {
            "user_message": message[:2000],
            "memory_context": memory_context,
        }

    try:
        reply = chat_client.chat(
            messages=[
                {"role": "system", "content": SMALL_TALK_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": (
                        json.dumps(user_payload, ensure_ascii=False)
                        if isinstance(user_payload, dict)
                        else user_payload
                    ),
                },
            ],
            format_schema=None,
        )
    except Exception as exc:
        return ToolResult(
            ok=False,
            tool_name="small_talk_chat",
            message="我暂时没法闲聊，请稍后再试。",
            error_code="SMALL_TALK_MODEL_ERROR",
            data={"error_type": type(exc).__name__},
        )

    cleaned = _clean_reply(reply)
    if not cleaned:
        cleaned = "我在，请继续说。"
    return ToolResult(
        ok=True,
        tool_name="small_talk_chat",
        message=cleaned,
        data={"model": settings.ollama_chat_model},
    )


def introduce_robot_skills(
    args: dict[str, Any],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    message = str(args.get("message") or "介绍一下你能做什么").strip()
    tools = _safe_tools_for_intro(context.get("available_tools", []))

    chat_client = context.get("chat_client")
    if chat_client is None:
        chat_client = OllamaClient(
            base_url=settings.ollama_base_url,
            model=settings.ollama_chat_model,
            fallback_model=settings.ollama_model,
            timeout_seconds=settings.ollama_chat_timeout_seconds,
            temperature=settings.ollama_chat_temperature,
        )

    user_payload = {
        "user_message": message[:1000],
        "available_tools": tools,
    }
    try:
        reply = chat_client.chat(
            messages=[
                {"role": "system", "content": SKILL_INTRO_SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            format_schema=None,
        )
    except Exception as exc:
        return ToolResult(
            ok=False,
            tool_name="introduce_robot_skills",
            message=_fallback_intro_message(tools),
            error_code="SKILL_INTRO_MODEL_ERROR",
            data={"error_type": type(exc).__name__},
        )

    cleaned = _clean_reply(reply)
    if not cleaned:
        cleaned = _fallback_intro_message(tools)
    return ToolResult(
        ok=True,
        tool_name="introduce_robot_skills",
        message=cleaned,
        data={"model": settings.ollama_chat_model, "tool_count": len(tools)},
    )


def _clean_reply(text: str) -> str:
    without_thinking = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
    return without_thinking.strip()


def _safe_tools_for_intro(raw_tools: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_tools, list):
        return []
    safe_tools: list[dict[str, Any]] = []
    allowed_keys = {
        "name",
        "description",
        "type",
        "risk_level",
        "response_target",
        "response_format",
        "args_schema",
    }
    for item in raw_tools:
        if not isinstance(item, dict):
            continue
        if item.get("name") == "small_talk_chat":
            continue
        safe_tools.append({key: item[key] for key in allowed_keys if key in item})
    return safe_tools


def _safe_memory_context(raw_context: Any) -> dict[str, Any]:
    if not isinstance(raw_context, dict):
        return {}
    short_turns = raw_context.get("short_term_turns")
    long_memories = raw_context.get("long_term_memories")
    safe_context: dict[str, Any] = {}
    if isinstance(short_turns, list):
        safe_context["short_term_turns"] = short_turns[-5:]
    if isinstance(long_memories, list):
        safe_context["long_term_memories"] = [str(item)[:500] for item in long_memories[:5]]
    return safe_context


def _fallback_intro_message(tools: list[dict[str, Any]]) -> str:
    if not tools:
        return "我可以根据已配置的白名单工具处理请求，但现在没有拿到可介绍的工具清单。"
    names = [str(tool.get("name")) for tool in tools if tool.get("name")]
    return "我可以使用这些已授权工具：" + "、".join(names) + "。你可以直接描述要做的事。"
