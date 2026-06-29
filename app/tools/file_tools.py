from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.tools.schemas import ActionDirective, GeneratedFile, ToolResult

DEMO_GROUP_FILE_NAME = "6c6ee6a5a15ac0a5188b1b3e82c5d737.png"
DEMO_GROUP_FILE_TYPE = "png"


def send_demo_group_file(
    args: dict[str, object],
    context: dict[str, Any],
    settings: Settings,
) -> ToolResult:
    open_conversation_id = str(context.get("open_conversation_id") or "").strip()
    if not open_conversation_id:
        return ToolResult(
            ok=False,
            tool_name="send_demo_group_file",
            message="无法发送文件：当前群聊缺少 openConversationId 映射。",
            error_code="OPEN_CONVERSATION_ID_MISSING",
            data={"conversation_id": context.get("conversation_id")},
        )

    file_path = Path(settings.workspace_dir) / "demo-files" / DEMO_GROUP_FILE_NAME
    if not file_path.exists() or not file_path.is_file():
        return ToolResult(
            ok=False,
            tool_name="send_demo_group_file",
            message=f"无法发送文件：默认文件不存在 {file_path}",
            error_code="DEMO_FILE_NOT_FOUND",
        )

    max_bytes = settings.max_upload_file_mb * 1024 * 1024
    if file_path.stat().st_size > max_bytes:
        return ToolResult(
            ok=False,
            tool_name="send_demo_group_file",
            message=f"无法发送文件：文件超过 {settings.max_upload_file_mb}MB",
            error_code="DEMO_FILE_TOO_LARGE",
        )

    return ToolResult(
        ok=True,
        tool_name="send_demo_group_file",
        message=f"准备发送测试文件：{DEMO_GROUP_FILE_NAME}",
        files=[
            GeneratedFile(
                path=str(file_path),
                file_name=DEMO_GROUP_FILE_NAME,
                file_type=DEMO_GROUP_FILE_TYPE,
            )
        ],
        suggested_actions=[
            ActionDirective(
                action="SEND_FILE_TO_GROUP",
                message_type="file",
                target_conversation_id=open_conversation_id,
                file_path=str(file_path),
                file_name=DEMO_GROUP_FILE_NAME,
                file_type=DEMO_GROUP_FILE_TYPE,
            )
        ],
        data={
            "reply_target": "group",
            "file_path": str(file_path),
            "file_name": DEMO_GROUP_FILE_NAME,
        },
    )
