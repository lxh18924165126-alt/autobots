from pathlib import Path
from typing import Any

import yaml

from app.core.config import Settings, get_settings
from app.tools.activation_code import apply_activation_code
from app.tools.approval_todo import create_private_approval_todo
from app.tools.base import ToolDefinition
from app.tools.chat_tools import introduce_robot_skills, small_talk_chat
from app.tools.demo_tools import test_group_reply, test_private_reply
from app.tools.file_tools import send_demo_group_file
from app.tools.memory_tools import forget_current_memory
from app.tools.middleware_installer import (
    send_middleware_installer_package,
    send_parameterized_platform_installer_package,
)
from app.tools.pmgo_task import create_pmgo_task
from app.tools.pmgo_task_batch import create_pmgo_task_batch
from app.tools.schemas import ToolResult
from app.tools.system_tools import generate_text_report, system_status
from app.tools.windows_command import WindowsCommandExecutor

PythonTool = Any


class ToolRegistry:
    def __init__(
        self,
        tools: list[ToolDefinition],
        *,
        settings: Settings | None = None,
        windows_executor: WindowsCommandExecutor | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.tools = {tool.name: tool for tool in tools}
        self.windows_executor = windows_executor or WindowsCommandExecutor()
        self.python_tools: dict[str, PythonTool] = {
            "introduce_robot_skills": introduce_robot_skills,
            "small_talk_chat": small_talk_chat,
            "system_status": system_status,
            "generate_text_report": generate_text_report,
            "test_private_reply": test_private_reply,
            "test_group_reply": test_group_reply,
            "send_demo_group_file": send_demo_group_file,
            "send_middleware_installer_package": send_middleware_installer_package,
            "send_parameterized_platform_installer_package": (
                send_parameterized_platform_installer_package
            ),
            "forget_current_memory": forget_current_memory,
            "create_private_approval_todo": create_private_approval_todo,
            "apply_activation_code": apply_activation_code,
            "create_pmgo_task": create_pmgo_task,
            "create_pmgo_task_batch": create_pmgo_task_batch,
        }

    @classmethod
    def from_config_file(
        cls,
        path: Path,
        *,
        settings: Settings | None = None,
    ) -> "ToolRegistry":
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        tools = [ToolDefinition.model_validate(item) for item in payload.get("tools", [])]
        return cls(tools, settings=settings)

    def list_tools_for_prompt(self) -> list[dict[str, Any]]:
        return [
            {
                "name": tool.name,
                "description": tool.description,
                "type": tool.type,
                "risk_level": tool.risk_level,
                "enabled": tool.enabled,
                "timeout_seconds": tool.timeout_seconds,
                "args_schema": tool.args_schema,
                "requires_confirmation": tool.requires_confirmation,
                "allow_any_group": tool.allow_any_group,
                "response_target": tool.response_target,
                "response_format": tool.response_format,
            }
            for tool in self.tools.values()
            if self.is_executable(tool.name)
        ]

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self.tools.get(name)

    def is_executable(self, name: str) -> bool:
        tool = self.get_tool(name)
        if tool is None or not tool.enabled:
            return False
        if tool.type == "python_function":
            return name in self.python_tools
        if tool.type == "windows_command":
            return tool.command_template is not None
        return tool.type == "local_http"

    def validate_args(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        tool = self._require_tool(name)
        sanitized: dict[str, Any] = {}
        for arg_name, schema in tool.args_schema.items():
            if schema.get("required") and arg_name not in args:
                raise ValueError(f"missing required argument: {arg_name}")
            if arg_name not in args:
                continue
            value = str(args[arg_name])
            pattern = schema.get("pattern")
            if pattern and re_fullmatch(pattern, value) is None:
                raise ValueError(f"argument does not match schema: {arg_name}")
            sanitized[arg_name] = value
        for arg_name, value in args.items():
            if arg_name not in sanitized:
                sanitized[arg_name] = value
        return sanitized

    def execute(self, name: str, args: dict[str, Any], context: dict[str, Any]) -> ToolResult:
        tool = self._require_tool(name)
        if not tool.enabled:
            raise ValueError(f"tool is disabled: {name}")
        sanitized_args = self.validate_args(name, args)
        if tool.type == "python_function":
            if name not in self.python_tools:
                raise ValueError(f"python tool is not registered: {name}")
            return self.python_tools[name](sanitized_args, context, self.settings)
        if tool.type == "windows_command":
            if tool.command_template is None:
                raise ValueError(f"windows command template is missing: {name}")
            result = self.windows_executor.execute(
                command_template=tool.command_template,
                args=sanitized_args,
                args_schema=tool.args_schema,
                timeout_seconds=tool.timeout_seconds,
            )
            result.tool_name = name
            return result
        raise ValueError(f"unsupported tool type: {tool.type}")

    def _require_tool(self, name: str) -> ToolDefinition:
        tool = self.get_tool(name)
        if tool is None:
            raise ValueError(f"tool not found: {name}")
        return tool


def re_fullmatch(pattern: str, value: str) -> Any:
    import re

    return re.fullmatch(pattern, value)
