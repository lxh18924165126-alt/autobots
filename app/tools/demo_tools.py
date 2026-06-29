from typing import Any

from app.core.config import Settings
from app.tools.schemas import ToolResult


def test_private_reply(
    args: dict[str, Any],
    _context: dict[str, Any],
    _settings: Settings,
) -> ToolResult:
    message = str(args.get("message") or "测试私聊工具已执行")
    return ToolResult(
        ok=True,
        tool_name="test_private_reply",
        message=f"测试私聊工具执行成功：{message}",
        data={"reply_target": "private"},
    )


def test_group_reply(
    args: dict[str, Any],
    _context: dict[str, Any],
    _settings: Settings,
) -> ToolResult:
    message = str(args.get("message") or "测试群聊工具已执行")
    return ToolResult(
        ok=True,
        tool_name="test_group_reply",
        message=f"测试群聊工具执行成功：{message}",
        data={"reply_target": "group"},
    )
