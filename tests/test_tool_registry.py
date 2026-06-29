from pathlib import Path

import pytest

from app.core.config import Settings
from app.tools.base import ToolDefinition
from app.tools.registry import ToolRegistry


def test_registry_loads_config_and_hides_command_template_from_prompt():
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"))

    tools = registry.list_tools_for_prompt()
    service_tool = next(tool for tool in tools if tool["name"] == "windows_service_status")
    private_demo_tool = next(tool for tool in tools if tool["name"] == "test_private_reply")
    group_demo_tool = next(tool for tool in tools if tool["name"] == "test_group_reply")
    small_talk_tool = next(tool for tool in tools if tool["name"] == "small_talk_chat")
    intro_tool = next(tool for tool in tools if tool["name"] == "introduce_robot_skills")
    parameterized_tool = next(
        tool for tool in tools if tool["name"] == "send_parameterized_platform_installer_package"
    )
    approval_todo_tool = next(
        tool for tool in tools if tool["name"] == "create_private_approval_todo"
    )
    activation_code_tool = next(tool for tool in tools if tool["name"] == "apply_activation_code")
    pmgo_task_tool = next(tool for tool in tools if tool["name"] == "create_pmgo_task")
    pmgo_batch_tool = next(tool for tool in tools if tool["name"] == "create_pmgo_task_batch")

    assert "command_template" not in service_tool
    assert service_tool["risk_level"] == "L0"
    assert service_tool["args_schema"]["service_name"]["required"] is True
    assert private_demo_tool["response_target"] == "private"
    assert group_demo_tool["response_target"] == "group"
    assert group_demo_tool["response_format"] == "text"
    assert small_talk_tool["risk_level"] == "L0"
    assert small_talk_tool["response_target"] == "current_session"
    assert small_talk_tool["args_schema"]["message"]["required"] is True
    assert intro_tool["risk_level"] == "L0"
    assert intro_tool["response_target"] == "current_session"
    assert intro_tool["args_schema"]["message"]["required"] is False
    assert parameterized_tool["allow_any_group"] is True
    assert parameterized_tool["response_format"] == "markdown"
    assert approval_todo_tool["risk_level"] == "L1"
    assert approval_todo_tool["requires_confirmation"] is False
    assert approval_todo_tool["response_target"] == "current_session"
    assert approval_todo_tool["response_format"] == "markdown"
    assert activation_code_tool["risk_level"] == "L1"
    assert activation_code_tool["requires_confirmation"] is False
    assert activation_code_tool["allow_any_group"] is True
    assert activation_code_tool["response_target"] == "current_session"
    assert activation_code_tool["response_format"] == "text"
    assert activation_code_tool["args_schema"]["project_name"]["required"] is False
    assert activation_code_tool["args_schema"]["reason"]["required"] is False
    assert activation_code_tool["args_schema"]["quantity"]["required"] is False
    assert pmgo_task_tool["risk_level"] == "L1"
    assert pmgo_task_tool["requires_confirmation"] is False
    assert pmgo_task_tool["allow_any_group"] is True
    assert pmgo_task_tool["response_target"] == "current_session"
    assert pmgo_task_tool["response_format"] == "markdown"
    assert pmgo_batch_tool["risk_level"] == "L1"
    assert pmgo_batch_tool["requires_confirmation"] is False
    assert pmgo_batch_tool["allow_any_group"] is True
    assert pmgo_batch_tool["response_target"] == "current_session"
    assert pmgo_batch_tool["response_format"] == "markdown"


def test_registry_rejects_disabled_tool_execution(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)

    with pytest.raises(ValueError, match="disabled"):
        registry.execute("restart_windows_service", {"service_name": "Spooler"}, context={})


def test_registry_generates_report_inside_workspace(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)

    result = registry.execute(
        "generate_text_report",
        {"title": "测试/报告", "content": "hello"},
        context={},
    )

    assert result.ok is True
    assert result.files[0].file_type == "txt"
    report_path = Path(result.files[0].path)
    assert report_path.exists()
    assert tmp_path.resolve() in report_path.resolve().parents


def test_registry_executes_demo_reply_tools(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)

    private_result = registry.execute(
        "test_private_reply",
        {"message": "hello private"},
        context={"thread_id": "thread-1"},
    )
    group_result = registry.execute(
        "test_group_reply",
        {"message": "hello group"},
        context={"thread_id": "thread-1"},
    )

    assert private_result.ok is True
    assert private_result.tool_name == "test_private_reply"
    assert "hello private" in private_result.message
    assert group_result.ok is True
    assert group_result.tool_name == "test_group_reply"
    assert "hello group" in group_result.message


def test_registry_demo_group_file_tool_creates_group_file_action(tmp_path):
    demo_file = tmp_path / "demo-files" / "6c6ee6a5a15ac0a5188b1b3e82c5d737.png"
    demo_file.parent.mkdir(parents=True)
    demo_file.write_bytes(b"png")
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)

    result = registry.execute(
        "send_demo_group_file",
        {},
        context={
            "conversation_type": "2",
            "conversation_id": "cid-1",
            "open_conversation_id": "open-cid-1",
        },
    )

    assert result.ok is True
    assert result.tool_name == "send_demo_group_file"
    assert result.files[0].file_name == "6c6ee6a5a15ac0a5188b1b3e82c5d737.png"
    assert result.suggested_actions[0].action == "SEND_FILE_TO_GROUP"
    assert result.suggested_actions[0].target_conversation_id == "open-cid-1"
    assert result.suggested_actions[0].file_type == "png"


def test_registry_demo_group_file_tool_requires_open_conversation_id(tmp_path):
    demo_file = tmp_path / "demo-files" / "6c6ee6a5a15ac0a5188b1b3e82c5d737.png"
    demo_file.parent.mkdir(parents=True)
    demo_file.write_bytes(b"png")
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)

    result = registry.execute(
        "send_demo_group_file",
        {},
        context={"conversation_type": "2", "conversation_id": "cid-1"},
    )

    assert result.ok is False
    assert result.error_code == "OPEN_CONVERSATION_ID_MISSING"
    assert result.suggested_actions == []


def test_registry_validate_args_rejects_missing_required_value():
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"))

    with pytest.raises(ValueError, match="service_name"):
        registry.validate_args("windows_service_status", {})


def test_registry_hides_unregistered_python_tool_from_prompt(tmp_path):
    settings = Settings(_env_file=None, workspace_dir=str(tmp_path))
    registry = ToolRegistry(
        [
            ToolDefinition(
                name="missing_python_tool",
                description="未注册工具",
                type="python_function",
                risk_level="L1",
            )
        ],
        settings=settings,
    )

    assert registry.list_tools_for_prompt() == []
    assert registry.is_executable("missing_python_tool") is False
