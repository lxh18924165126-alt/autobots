from pathlib import Path

from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.policy.guard import PolicyGuard
from app.policy.loader import PolicyLoader
from app.tools.base import ToolDefinition
from app.tools.registry import ToolRegistry


def _message(**overrides):
    payload = {
        "msgId": "msg-1",
        "conversationId": "example_conversation_id",
        "conversationType": "2",
        "senderStaffId": "example_userid",
        "isInAtList": True,
        "msgtype": "text",
        "text": {"content": "查一下系统状态"},
    }
    payload.update(overrides)
    return DingTalkIncomingMessage.model_validate(payload)


def _guard(tmp_path, *, require_group_whitelist: bool = True):
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path),
        security_require_group_whitelist=require_group_whitelist,
    )
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    policy = PolicyLoader.from_files(Path("config/policy.yaml"), Path("config/groups.yaml"))
    return PolicyGuard(settings=settings, tool_registry=registry, policy=policy)


def test_policy_guard_allows_authorized_l0_tool(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(),
        tool_name="system_status",
        tool_args={},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False
    assert decision.sanitized_tool_args == {}


def test_policy_guard_allows_default_user_small_talk_tool(tmp_path):
    guard = _guard(tmp_path)

    decisions = [
        guard.evaluate(
            message=_message(senderStaffId="unknown_user"),
            tool_name="small_talk_chat",
            tool_args={"message": "你好"},
        ),
        guard.evaluate(
            message=_message(senderStaffId="unknown_user"),
            tool_name="introduce_robot_skills",
            tool_args={"message": "你会什么"},
        ),
    ]

    assert all(decision.allowed is True for decision in decisions)
    assert all(decision.require_confirmation is False for decision in decisions)
    assert decisions[0].sanitized_tool_args == {"message": "你好"}
    assert decisions[1].sanitized_tool_args == {"message": "你会什么"}


def test_policy_guard_rejects_unknown_or_disabled_tool(tmp_path):
    guard = _guard(tmp_path)

    missing = guard.evaluate(message=_message(), tool_name="missing_tool", tool_args={})
    disabled = guard.evaluate(
        message=_message(),
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
    )

    assert missing.allowed is False
    assert missing.denied_code == "TOOL_NOT_FOUND"
    assert disabled.allowed is False
    assert disabled.denied_code == "TOOL_DISABLED"


def test_policy_guard_rejects_unregistered_python_executor(tmp_path):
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
    policy = PolicyLoader.from_files(Path("config/policy.yaml"), Path("config/groups.yaml"))
    policy.users["example_userid"]["allowed_tools"] = ["*"]
    policy.groups["example_conversation_id"]["allowed_tools"] = ["*"]
    guard = PolicyGuard(settings=settings, tool_registry=registry, policy=policy)

    decision = guard.evaluate(
        message=_message(),
        tool_name="missing_python_tool",
        tool_args={},
    )

    assert decision.allowed is False
    assert decision.denied_code == "TOOL_EXECUTOR_MISSING"


def test_policy_guard_rejects_unlisted_group_when_required(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(conversationId="unknown_group"),
        tool_name="system_status",
        tool_args={},
    )

    assert decision.allowed is False
    assert decision.denied_code == "GROUP_NOT_ALLOWED"


def test_policy_guard_allows_any_group_tool_for_unknown_group(tmp_path):
    guard = _guard(tmp_path)

    decisions = [
        guard.evaluate(
            message=_message(conversationId="unknown_group", senderStaffId="unknown_user"),
            tool_name=tool_name,
            tool_args={},
        )
        for tool_name in (
            "send_middleware_installer_package",
            "send_parameterized_platform_installer_package",
        )
    ]

    assert all(decision.allowed is True for decision in decisions)
    assert all(decision.require_confirmation is False for decision in decisions)


def test_policy_guard_denies_any_group_tool_when_group_is_disabled(tmp_path):
    guard = _guard(tmp_path)
    guard.policy.group_settings["disabled_group"] = {"enabled": False}

    decisions = [
        guard.evaluate(
            message=_message(conversationId="disabled_group", senderStaffId="unknown_user"),
            tool_name=tool_name,
            tool_args={},
        )
        for tool_name in (
            "send_middleware_installer_package",
            "send_parameterized_platform_installer_package",
        )
    ]

    assert all(decision.allowed is False for decision in decisions)
    assert all(decision.denied_code == "GROUP_DISABLED" for decision in decisions)


def test_policy_guard_rejects_message_without_sender_identity(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(senderStaffId=""),
        tool_name="system_status",
        tool_args={},
    )

    assert decision.allowed is False
    assert decision.denied_code == "USER_NOT_ALLOWED"


def test_policy_guard_allows_default_org_member_for_approval_todo_tool(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(senderStaffId="unknown_user"),
        tool_name="create_private_approval_todo",
        tool_args={},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False
    assert decision.sanitized_tool_args == {}


def test_policy_guard_allows_approval_todo_tool_without_confirmation(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(senderStaffId="example_userid"),
        tool_name="create_private_approval_todo",
        tool_args={},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False
    assert decision.sanitized_tool_args == {}


def test_policy_guard_allows_activation_code_tool_without_confirmation(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(senderStaffId="example_userid"),
        tool_name="apply_activation_code",
        tool_args={"project_name": "项目A", "reason": "客户续费"},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False
    assert decision.sanitized_tool_args == {
        "project_name": "项目A",
        "reason": "客户续费",
    }


def test_policy_guard_allows_activation_code_tool_for_authorized_user_in_unknown_group(
    tmp_path,
):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(
            conversationId="unknown_group",
            senderStaffId="example_userid",
        ),
        tool_name="apply_activation_code",
        tool_args={"project_name": "项目A", "reason": "客户续费"},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False


def test_policy_guard_allows_default_org_member_for_activation_code_tool(tmp_path):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(senderStaffId="unknown_user"),
        tool_name="apply_activation_code",
        tool_args={"project_name": "项目A", "reason": "客户续费"},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False
    assert decision.sanitized_tool_args == {
        "project_name": "项目A",
        "reason": "客户续费",
    }


def test_policy_guard_allows_default_user_demo_tool_when_group_whitelist_disabled(
    tmp_path,
):
    guard = _guard(tmp_path, require_group_whitelist=False)

    decision = guard.evaluate(
        message=_message(
            conversationId="new_group",
            senderStaffId="new_user",
            text={"content": "测试群聊工具，内容 hello group"},
        ),
        tool_name="test_group_reply",
        tool_args={"message": "hello group"},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False


def test_policy_guard_allows_default_org_member_to_use_all_tools(tmp_path):
    guard = _guard(tmp_path, require_group_whitelist=False)

    decision = guard.evaluate(
        message=_message(conversationId="new_group", senderStaffId="new_user"),
        tool_name="system_status",
        tool_args={},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False


def test_policy_guard_allows_default_org_member_all_tools_in_configured_group(
    tmp_path,
):
    guard = _guard(tmp_path)

    decision = guard.evaluate(
        message=_message(
            conversationId="example_open_conversation_id",
            senderStaffId="new_user",
        ),
        tool_name="system_status",
        tool_args={},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is False


def test_policy_guard_requires_confirmation_for_l3_enabled_tool(tmp_path):
    guard = _guard(tmp_path)
    tool = guard.tool_registry.tools["restart_windows_service"]
    tool.enabled = True
    guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "restart_windows_service"
    )

    decision = guard.evaluate(
        message=_message(),
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
    )

    assert decision.allowed is True
    assert decision.require_confirmation is True
    assert decision.sanitized_tool_args == {"service_name": "Spooler"}


def test_policy_guard_rejects_l4_tool(tmp_path):
    guard = _guard(tmp_path)
    tool = guard.tool_registry.tools["system_status"]
    tool.risk_level = "L4"

    decision = guard.evaluate(message=_message(), tool_name="system_status", tool_args={})

    assert decision.allowed is False
    assert decision.denied_code == "RISK_L4_DENIED"
