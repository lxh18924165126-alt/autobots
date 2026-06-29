import re
from pathlib import Path
from typing import Any

from app.agent.confirmation import ConfirmationManager
from app.agent.graph import AgentGraphFactory
from app.agent.memory import MemoryService
from app.agent.nodes import AgentNodes
from app.agent.state import AgentState
from app.core.config import Settings, get_settings
from app.dingtalk.actions import build_dingtalk_action_executor
from app.dingtalk.models import DingTalkIncomingMessage
from app.llm.ollama_client import OllamaClient
from app.llm.planner import LLMPlanner
from app.llm.schemas import PlanResponse
from app.policy.guard import PolicyGuard
from app.policy.loader import PolicyLoader
from app.storage.db import init_database
from app.storage.repositories import TaskRepository
from app.tools.registry import ToolRegistry
from app.tools.schemas import ActionDirective, ToolResult

LEADING_AT_MENTION_PATTERN = re.compile(r"^\s*@\S+\s*")


class AgentOrchestrator:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        tool_registry: ToolRegistry | None = None,
        planner=None,
        action_executor=None,
        memory_service: MemoryService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        init_database(self.settings)
        self.tool_registry = tool_registry or ToolRegistry.from_config_file(
            Path("config/tools.yaml"),
            settings=self.settings,
        )
        self.policy = PolicyLoader.from_files(
            Path("config/policy.yaml"),
            Path("config/groups.yaml"),
        )
        self.policy_guard = PolicyGuard(
            settings=self.settings,
            tool_registry=self.tool_registry,
            policy=self.policy,
        )
        self.confirmation_manager = ConfirmationManager(settings=self.settings, policy=self.policy)
        self.planner = planner or LLMPlanner(
            OllamaClient(
                base_url=self.settings.ollama_base_url,
                model=self.settings.ollama_model,
                fallback_model=self.settings.ollama_fallback_model,
                timeout_seconds=self.settings.ollama_timeout_seconds,
                temperature=self.settings.ollama_temperature,
            )
        )
        self.action_executor = action_executor or build_dingtalk_action_executor(self.settings)
        self.memory_service = memory_service or MemoryService(settings=self.settings)
        self.nodes = AgentNodes(
            planner=self.planner,
            policy_guard=self.policy_guard,
            tool_registry=self.tool_registry,
            confirmation_manager=self.confirmation_manager,
            action_executor=self.action_executor,
            memory_service=self.memory_service,
        )
        self.graph = AgentGraphFactory(settings=self.settings, nodes=self.nodes).compile()

    def build_thread_id(self, message: DingTalkIncomingMessage) -> str:
        sender = message.sender_staff_id or "anonymous"
        if message.is_private_chat:
            return sender
        return f"{message.conversation_id}:{sender}"

    def build_initial_state(self, message: DingTalkIncomingMessage) -> AgentState:
        group_settings = self.policy.group_settings.get(message.conversation_id, {})
        attachments = [
            item.model_dump(mode="json") for item in message.message_attachments
        ]
        return {
            "message": message,
            "user_id": message.sender_staff_id,
            "conversation_id": message.conversation_id,
            "conversation_type": message.conversation_type,
            "conversation_title": message.conversation_title,
            "open_conversation_id": group_settings.get("open_conversation_id") or None,
            "group_settings": group_settings,
            "session_webhook": message.session_webhook,
            "session_webhook_expired_time": message.session_webhook_expired_time,
            "thread_id": self.build_thread_id(message),
            "text": message.text_content,
            "dingtalk_attachments": attachments,
            "message_attachments": attachments,
            "available_tools": self.tool_registry.list_tools_for_prompt(),
            "memory_scope": None,
            "memory_context": None,
            "memory_write_decision": None,
            "plan": None,
            "policy_decision": None,
            "tool_result": None,
            "actions": [],
            "final_reply": None,
            "error_code": None,
            "error_message": None,
            "task_no": None,
            "need_confirmation": False,
            "audit_events": [],
        }

    def invoke(self, message: DingTalkIncomingMessage) -> AgentState:
        state = self.build_initial_state(message)
        result = self.graph.invoke(
            state,
            config={"configurable": {"thread_id": state["thread_id"]}},
        )
        return result

    def handle_confirmation_message(
        self,
        message: DingTalkIncomingMessage,
    ) -> AgentState | None:
        confirmation = self.confirmation_manager.handle_text(
            self._confirmation_text(message.text_content),
            sender_staff_id=message.sender_staff_id or "",
            conversation_id=message.conversation_id,
        )
        if confirmation.code == "CONFIRMATION_NOT_COMMAND":
            return None

        state = self.build_initial_state(message)
        state["task_no"] = confirmation.task_no
        if not confirmation.ok:
            state["confirmation_status"] = "failed"
            state["error_code"] = confirmation.code
            state["error_message"] = confirmation.message
            state["final_reply"] = confirmation.message
            state["actions"] = [self._session_reply(confirmation.message)]
            return self._send_and_audit(state)

        if confirmation.action == "cancel":
            state["confirmation_status"] = "cancelled"
            state["final_reply"] = confirmation.message
            state["actions"] = [self._session_reply(confirmation.message)]
            return self._send_and_audit(state)

        task = confirmation.task
        if task is None or not task.tool_name:
            state["confirmation_status"] = "failed"
            state["error_code"] = "CONFIRMATION_TASK_INVALID"
            state["error_message"] = "确认任务缺少工具信息"
            state["final_reply"] = "确认任务缺少工具信息，无法执行。"
            state["actions"] = [self._session_reply(state["final_reply"])]
            return self._send_and_audit(state)

        state["confirmation_status"] = "confirmed"
        state["plan"] = self._plan_from_confirmed_task(task)
        decision = self.policy_guard.evaluate(
            message=message,
            tool_name=task.tool_name,
            tool_args=task.tool_args_json or {},
            skip_confirmation_gate=True,
        )
        state["policy_decision"] = decision
        state["need_confirmation"] = False
        state["audit_events"].append(
            {
                "event": "confirmation.policy_evaluated",
                "allowed": decision.allowed,
            }
        )
        if not decision.allowed:
            state = self.nodes.decide_actions_node(state)
            state = self._send_and_audit(state)
            self._update_confirmed_task_result(state)
            return state

        state = self.nodes.execute_tool_node(state)
        state = self.nodes.summarize_node(state)
        state = self.nodes.decide_actions_node(state)
        state = self._send_and_audit(state)
        self._update_confirmed_task_result(state)
        return state

    def _plan_from_confirmed_task(self, task: Any) -> PlanResponse:
        tool = self.tool_registry.get_tool(task.tool_name)
        risk_level = task.risk_level if task.risk_level in {"L0", "L1", "L2", "L3", "L4"} else "L2"
        response_target = (
            tool.response_target
            if tool is not None and tool.response_target is not None
            else "current_session"
        )
        response_format = (
            tool.response_format
            if tool is not None and tool.response_format is not None
            else "text"
        )
        return PlanResponse(
            intent="run_tool",
            confidence=1.0,
            user_message_summary="用户确认执行已登记任务",
            tool_name=task.tool_name,
            tool_args=task.tool_args_json or {},
            risk_level=risk_level,
            need_confirmation=False,
            response_target=response_target,
            response_format=response_format,
            reply_text=None,
            reasoning_summary="确认消息恢复执行待确认任务",
        )

    def _send_and_audit(self, state: AgentState) -> AgentState:
        state = self.nodes.send_actions_node(state)
        return self.nodes.audit_node(state)

    @staticmethod
    def _confirmation_text(text: str) -> str:
        return LEADING_AT_MENTION_PATTERN.sub("", text, count=1)

    @staticmethod
    def _session_reply(content: str) -> ActionDirective:
        return ActionDirective(
            action="SESSION_REPLY",
            message_type="text",
            content=content,
        )

    def _update_confirmed_task_result(self, state: AgentState) -> None:
        task_no = state.get("task_no")
        if not task_no:
            return
        tool_result = state.get("tool_result")
        if isinstance(tool_result, ToolResult):
            result_payload = tool_result.model_dump(mode="json")
            status = "COMPLETED" if tool_result.ok else "FAILED"
            error_message = tool_result.error_code
        else:
            result_payload = {
                "ok": False,
                "error_code": state.get("error_code"),
                "message": state.get("error_message") or state.get("final_reply"),
            }
            status = "FAILED"
            error_message = state.get("error_message") or state.get("error_code")
        from app.storage.db import get_engine

        engine = get_engine(self.settings.database_url)
        with TaskRepository.session_scope(engine) as session:
            TaskRepository(session).update_result(
                task_no,
                result=result_payload,
                status=status,
                error_message=error_message,
            )
