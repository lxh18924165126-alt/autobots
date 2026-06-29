from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.policy.loader import PolicyConfig
from app.policy.models import PolicyDecision
from app.tools.registry import ToolRegistry


class PolicyGuard:
    def __init__(
        self,
        *,
        settings: Settings,
        tool_registry: ToolRegistry,
        policy: PolicyConfig,
    ) -> None:
        self.settings = settings
        self.tool_registry = tool_registry
        self.policy = policy

    def evaluate(
        self,
        *,
        message: DingTalkIncomingMessage,
        tool_name: str,
        tool_args: dict[str, object],
        skip_confirmation_gate: bool = False,
    ) -> PolicyDecision:
        tool = self.tool_registry.get_tool(tool_name)
        if tool is None:
            return self._deny("TOOL_NOT_FOUND", "工具不存在")
        if not tool.enabled:
            return self._deny("TOOL_DISABLED", "工具未启用")
        if not self.tool_registry.is_executable(tool_name):
            return self._deny("TOOL_EXECUTOR_MISSING", "工具执行器未注册")

        group_decision = self._evaluate_group(message, tool_name)
        if group_decision is not None:
            return group_decision

        user_decision = self._evaluate_user(message, tool_name)
        if user_decision is not None:
            return user_decision

        try:
            sanitized_args = self.tool_registry.validate_args(tool_name, tool_args)
        except ValueError as exc:
            return self._deny("TOOL_ARGS_INVALID", str(exc))

        if tool.risk_level == "L4":
            return self._deny("RISK_L4_DENIED", "L4 风险工具禁止执行")

        risk_policy = self.policy.risk.get(tool.risk_level, {})
        risk_denied = bool(risk_policy.get("deny"))
        if risk_denied:
            return self._deny("RISK_DENIED", "当前风险等级禁止执行")

        require_confirmation = (
            bool(risk_policy.get("require_confirmation"))
            or tool.risk_level == "L3"
            or tool.requires_confirmation
        )
        if skip_confirmation_gate:
            require_confirmation = False

        return PolicyDecision(
            allowed=True,
            reason="允许执行" if not require_confirmation else "需要二次确认",
            require_confirmation=require_confirmation,
            sanitized_tool_args=sanitized_args,
        )

    def _evaluate_group(
        self,
        message: DingTalkIncomingMessage,
        tool_name: str,
    ) -> PolicyDecision | None:
        if not message.is_group_chat:
            return None
        tool = self.tool_registry.get_tool(tool_name)
        group_settings = self.policy.group_settings.get(message.conversation_id)
        allow_any_group = bool(tool and tool.allow_any_group)
        if (
            self.settings.security_require_group_whitelist
            and group_settings is None
            and not allow_any_group
        ):
            return self._deny("GROUP_NOT_ALLOWED", "群聊未在白名单中")
        if group_settings is not None and not group_settings.get("enabled", True):
            return self._deny("GROUP_DISABLED", "群聊未启用")

        group_policy = self.policy.groups.get(message.conversation_id, {})
        allowed_tools = set(group_policy.get("allowed_tools", []))
        if (
            allowed_tools
            and "*" not in allowed_tools
            and tool_name not in allowed_tools
            and not allow_any_group
        ):
            return self._deny("GROUP_TOOL_NOT_ALLOWED", "群聊无权使用该工具")
        return None

    def _evaluate_user(
        self,
        message: DingTalkIncomingMessage,
        tool_name: str,
    ) -> PolicyDecision | None:
        if not message.sender_staff_id:
            return self._deny("USER_NOT_ALLOWED", "缺少用户身份")
        user_policy = self.policy.users.get(message.sender_staff_id)
        if user_policy is None:
            user_policy = self.policy.users.get("*")
        if user_policy is None:
            return self._deny("USER_NOT_ALLOWED", "用户未授权")
        allowed_tools = set(user_policy.get("allowed_tools", []))
        if "*" not in allowed_tools and tool_name not in allowed_tools:
            return self._deny("USER_TOOL_NOT_ALLOWED", "用户无权使用该工具")
        return None

    @staticmethod
    def _deny(code: str, reason: str) -> PolicyDecision:
        return PolicyDecision(
            allowed=False,
            reason=reason,
            require_confirmation=False,
            denied_code=code,
            sanitized_tool_args={},
        )
