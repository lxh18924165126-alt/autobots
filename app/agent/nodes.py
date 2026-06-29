import inspect
import logging
import re
from datetime import datetime, timezone
from typing import Any

from app.agent.confirmation import ConfirmationManager
from app.agent.memory import MemoryService
from app.agent.state import AgentState
from app.llm.json_utils import LLMParseError
from app.llm.schemas import PlanResponse
from app.policy.guard import PolicyGuard
from app.storage.db import get_engine
from app.storage.repositories import PmgoTaskBatchRepository, PmgoTaskRequestRepository
from app.tools.registry import ToolRegistry
from app.tools.schemas import ActionDirective, ToolResult

logger = logging.getLogger(__name__)

ACTIVATION_CODE_TOOL_NAME = "apply_activation_code"
PMGO_TASK_TOOL_NAME = "create_pmgo_task"
PMGO_BATCH_TASK_TOOL_NAME = "create_pmgo_task_batch"
INSTALLER_TOOL_NAMES = {
    "send_middleware_installer_package",
    "send_parameterized_platform_installer_package",
}
PMGO_TASK_MISROUTE_TOOL_NAMES = {
    None,
    "small_talk_chat",
    "send_demo_group_file",
    *INSTALLER_TOOL_NAMES,
}
ACTIVATION_CODE_REQUEST_PATTERN = re.compile(
    r"(激活码|授权码|注册码)"
    r".{0,16}"
    r"(要|来个|来一个|给我|给|拿|发|生成|开通|开|弄|办)"
    r"|"
    r"(申请|要|来个|来一个|给我|给|拿|发|生成|开通|开|弄|办)"
    r".{0,16}"
    r"(激活码|授权码|注册码)"
)
ACTIVATION_CODE_INFO_QUESTION_PATTERN = re.compile(
    r"(怎么|如何|怎样).{0,8}(申请|获取|拿|办理).{0,8}(激活码|授权码|注册码)"
    r"|"
    r"(激活码|授权码|注册码).{0,16}(流程|规则|说明|教程|文档|怎么|如何|怎样)"
)
PMGO_TASK_REQUEST_PATTERN = re.compile(
    r"(创建|记录|登记|新增|提交|提个|提一个|安排|建|加).{0,24}(任务|需求|问题|缺陷|bug|BUG|工作项)"
    r"|"
    r"(任务|需求|问题|缺陷|bug|BUG|工作项).{0,16}(创建|记录|登记|新增|提交|安排|建|加)"
)
PMGO_TASK_INFO_QUESTION_PATTERN = re.compile(
    r"(怎么|如何|怎样).{0,12}(创建|记录|提交).{0,12}(任务|需求|工作项)"
    r"|"
    r"(任务|需求|工作项).{0,16}(流程|规则|说明|教程|文档|怎么|如何|怎样|查询|查看)"
)
PMGO_BATCH_TASK_REQUEST_PATTERN = re.compile(
    r"(批量|多条|一批|大量).{0,24}(创建|新增|提交|登记|建单|拆分).{0,24}(任务|需求|工作项)"
    r"|"
    r"(拆分|分析).{0,16}(需求|任务).{0,16}(创建|建单|提交|登记)"
    r"|"
    r"(需求|任务).{0,16}(批量|多条|一批|大量).{0,16}(创建|建单|提交|登记)"
)


class AgentNodes:
    def __init__(
        self,
        *,
        planner: Any,
        policy_guard: PolicyGuard,
        tool_registry: ToolRegistry,
        confirmation_manager: ConfirmationManager,
        action_executor: Any,
        memory_service: MemoryService | None = None,
    ) -> None:
        self.planner = planner
        self.policy_guard = policy_guard
        self.tool_registry = tool_registry
        self.confirmation_manager = confirmation_manager
        self.action_executor = action_executor
        self.memory_service = memory_service

    def load_context_node(self, state: AgentState) -> AgentState:
        message = state.get("message")
        if self.memory_service is not None and message is not None:
            context = self.memory_service.load_context(
                message,
                thread_id=state["thread_id"],
            )
            state["memory_scope"] = context.scope
            state["memory_context"] = context
            state["audit_events"].append(
                {
                    "event": "memory.loaded",
                    "short_term_count": len(context.short_term_turns),
                    "long_term_count": len(context.long_term_memories),
                    "warnings": context.warnings,
                }
            )
        state["audit_events"].append({"event": "context.loaded"})
        return state

    def plan_node(self, state: AgentState) -> AgentState:
        pending_pmgo_batch_plan = self._pmgo_batch_pending_project_answer_plan(state)
        if pending_pmgo_batch_plan is not None:
            state["plan"] = pending_pmgo_batch_plan
            state["audit_events"].append(
                {
                    "event": "plan.created",
                    "intent": pending_pmgo_batch_plan.intent,
                    "source": "pmgo_batch.pending_project",
                }
            )
            return state

        pending_pmgo_plan = self._pmgo_pending_project_answer_plan(state)
        if pending_pmgo_plan is not None:
            state["plan"] = pending_pmgo_plan
            state["audit_events"].append(
                {
                    "event": "plan.created",
                    "intent": pending_pmgo_plan.intent,
                    "source": "pmgo.pending_project",
                }
            )
            return state

        try:
            plan = self._planner_plan(
                text=state["text"],
                available_tools=state["available_tools"],
                memory_context=state.get("memory_context"),
            )
        except LLMParseError as exc:
            state["error_code"] = exc.code
            state["error_message"] = exc.message
            state["audit_events"].append({"event": "plan.failed", "code": exc.code})
            return state

        if self._should_force_activation_code_tool(state, plan):
            plan = PlanResponse(
                intent="run_tool",
                confidence=max(plan.confidence, 0.85),
                user_message_summary=plan.user_message_summary or "用户申请激活码",
                tool_name=ACTIVATION_CODE_TOOL_NAME,
                tool_args={},
                risk_level="L1",
                need_confirmation=False,
                confirmation_text=None,
                response_target="current_session",
                response_format="text",
                reply_text=None,
                reasoning_summary="文本明确包含激活码申请意图，纠正为激活码审批工具",
            )
        elif self._should_force_pmgo_batch_task_tool(state, plan):
            plan = PlanResponse(
                intent="run_tool",
                confidence=max(plan.confidence, 0.85),
                user_message_summary=plan.user_message_summary or "用户要求批量创建 PMGO 任务",
                tool_name=PMGO_BATCH_TASK_TOOL_NAME,
                tool_args={},
                risk_level="L1",
                need_confirmation=False,
                confirmation_text=None,
                response_target="current_session",
                response_format="markdown",
                reply_text=None,
                reasoning_summary=(
                    "文本明确包含批量拆分和创建任务意图，纠正为 PMGO 批量任务创建工具"
                ),
            )
        elif self._should_force_pmgo_task_tool(state, plan):
            plan = PlanResponse(
                intent="run_tool",
                confidence=max(plan.confidence, 0.85),
                user_message_summary=plan.user_message_summary or "用户要求创建 PMGO 任务",
                tool_name=PMGO_TASK_TOOL_NAME,
                tool_args={},
                risk_level="L1",
                need_confirmation=False,
                confirmation_text=None,
                response_target="current_session",
                response_format="markdown",
                reply_text=None,
                reasoning_summary="文本明确包含创建任务/需求/问题意图，纠正为 PMGO 任务创建工具",
            )
        elif plan.intent == "require_confirmation" and plan.tool_name:
            plan = plan.model_copy(update={"intent": "run_tool", "reply_text": None})
        elif self._should_fallback_to_small_talk(plan):
            plan = self._small_talk_plan(state, plan)
        state["plan"] = plan
        state["audit_events"].append({"event": "plan.created", "intent": plan.intent})
        return state

    def _planner_plan(
        self,
        *,
        text: str,
        available_tools: list[dict[str, Any]],
        memory_context: Any,
    ) -> PlanResponse:
        signature = inspect.signature(self.planner.plan)
        if "memory_context" in signature.parameters:
            return self.planner.plan(
                text=text,
                available_tools=available_tools,
                memory_context=memory_context,
            )
        return self.planner.plan(text=text, available_tools=available_tools)

    def _pmgo_pending_project_answer_plan(self, state: AgentState) -> PlanResponse | None:
        if not self.tool_registry.is_executable(PMGO_TASK_TOOL_NAME):
            return None
        text = str(state.get("text") or "")
        if PMGO_TASK_REQUEST_PATTERN.search(text):
            return None
        if not self._has_active_pmgo_pending_project_answer(state):
            return None
        return PlanResponse(
            intent="run_tool",
            confidence=1.0,
            user_message_summary="用户补充 PMGO 任务所属项目",
            tool_name=PMGO_TASK_TOOL_NAME,
            tool_args={},
            risk_level="L1",
            need_confirmation=False,
            confirmation_text=None,
            response_target="current_session",
            response_format="markdown",
            reply_text=None,
            reasoning_summary="检测到未完成的 PMGO 项目追问，跳过重新意图识别并继续创建任务",
        )

    def _pmgo_batch_pending_project_answer_plan(self, state: AgentState) -> PlanResponse | None:
        if not self.tool_registry.is_executable(PMGO_BATCH_TASK_TOOL_NAME):
            return None
        text = str(state.get("text") or "")
        if PMGO_BATCH_TASK_REQUEST_PATTERN.search(text) or PMGO_TASK_REQUEST_PATTERN.search(text):
            return None
        if not self._has_active_pmgo_batch_pending_project_answer(state):
            return None
        return PlanResponse(
            intent="run_tool",
            confidence=1.0,
            user_message_summary="用户补充 PMGO 批量任务所属项目",
            tool_name=PMGO_BATCH_TASK_TOOL_NAME,
            tool_args={},
            risk_level="L1",
            need_confirmation=False,
            confirmation_text=None,
            response_target="current_session",
            response_format="markdown",
            reply_text=None,
            reasoning_summary=(
                "检测到未完成的 PMGO 批量项目追问，跳过重新意图识别并继续预览批量任务"
            ),
        )

    def _has_active_pmgo_batch_pending_project_answer(self, state: AgentState) -> bool:
        conversation_id = str(state.get("conversation_id") or "")
        sender_staff_id = str(state.get("user_id") or "")
        if not conversation_id or not sender_staff_id:
            return False
        clarification_key = f"{conversation_id}:{sender_staff_id}"
        engine = get_engine(self.policy_guard.settings.database_url)
        with PmgoTaskBatchRepository.session_scope(engine) as session:
            pending = PmgoTaskBatchRepository(session).get_active_pending_project(
                clarification_key,
                now=datetime.now(timezone.utc),
            )
            return pending is not None

    def _has_active_pmgo_pending_project_answer(self, state: AgentState) -> bool:
        conversation_id = str(state.get("conversation_id") or "")
        sender_staff_id = str(state.get("user_id") or "")
        if not conversation_id or not sender_staff_id:
            return False
        clarification_key = f"{conversation_id}:{sender_staff_id}"
        engine = get_engine(self.policy_guard.settings.database_url)
        with PmgoTaskRequestRepository.session_scope(engine) as session:
            pending = PmgoTaskRequestRepository(session).get_active_pending(
                clarification_key,
                now=datetime.now(timezone.utc),
            )
            return pending is not None

    def _should_force_activation_code_tool(
        self,
        state: AgentState,
        plan: PlanResponse,
    ) -> bool:
        if not self.tool_registry.is_executable(ACTIVATION_CODE_TOOL_NAME):
            return False
        if plan.intent == "reject" or plan.tool_name == ACTIVATION_CODE_TOOL_NAME:
            return False
        if (
            plan.intent == "run_tool"
            and plan.tool_name not in {None, "small_talk_chat", *INSTALLER_TOOL_NAMES}
        ):
            return False
        text = str(state.get("text") or "")
        if ACTIVATION_CODE_INFO_QUESTION_PATTERN.search(text):
            return False
        if not ACTIVATION_CODE_REQUEST_PATTERN.search(text):
            return False
        return True

    def _should_force_pmgo_task_tool(
        self,
        state: AgentState,
        plan: PlanResponse,
    ) -> bool:
        if not self.tool_registry.is_executable(PMGO_TASK_TOOL_NAME):
            return False
        if plan.intent == "reject" or plan.tool_name == PMGO_TASK_TOOL_NAME:
            return False
        if plan.intent == "run_tool" and plan.tool_name not in PMGO_TASK_MISROUTE_TOOL_NAMES:
            return False
        text = str(state.get("text") or "")
        if PMGO_TASK_INFO_QUESTION_PATTERN.search(text):
            return False
        return bool(PMGO_TASK_REQUEST_PATTERN.search(text))

    def _should_force_pmgo_batch_task_tool(
        self,
        state: AgentState,
        plan: PlanResponse,
    ) -> bool:
        if not self.tool_registry.is_executable(PMGO_BATCH_TASK_TOOL_NAME):
            return False
        if plan.intent == "reject" or plan.tool_name == PMGO_BATCH_TASK_TOOL_NAME:
            return False
        if plan.intent == "run_tool" and plan.tool_name not in {
            None,
            "small_talk_chat",
            PMGO_TASK_TOOL_NAME,
            *PMGO_TASK_MISROUTE_TOOL_NAMES,
        }:
            return False
        text = str(state.get("text") or "")
        if PMGO_TASK_INFO_QUESTION_PATTERN.search(text):
            return False
        return bool(PMGO_BATCH_TASK_REQUEST_PATTERN.search(text))

    def _should_fallback_to_small_talk(self, plan: PlanResponse) -> bool:
        if plan.intent == "reject":
            return False
        if not self.tool_registry.is_executable("small_talk_chat"):
            return False
        if plan.confidence < 0.6:
            return True
        if plan.intent != "run_tool":
            return True
        return not bool(plan.tool_name)

    @staticmethod
    def _small_talk_plan(state: AgentState, plan: PlanResponse) -> PlanResponse:
        return plan.model_copy(
            update={
                "intent": "run_tool",
                "tool_name": "small_talk_chat",
                "tool_args": {"message": state["text"]},
                "risk_level": "L0",
                "need_confirmation": False,
                "confirmation_text": None,
                "response_target": "current_session",
                "response_format": "text",
                "reply_text": None,
                "reasoning_summary": (
                    f"{plan.reasoning_summary}；未匹配明确业务工具，归类为闲聊工具"
                ),
            }
        )

    def policy_node(self, state: AgentState) -> AgentState:
        plan = state["plan"]
        message = state["message"]
        if plan is None or message is None or plan.tool_name is None:
            state["error_code"] = "POLICY_INPUT_MISSING"
            state["error_message"] = "策略校验缺少工具或消息"
            return state
        decision = self.policy_guard.evaluate(
            message=message,
            tool_name=plan.tool_name,
            tool_args=plan.tool_args,
        )
        state["policy_decision"] = decision
        state["need_confirmation"] = decision.require_confirmation
        state["audit_events"].append(
            {
                "event": "policy.evaluated",
                "allowed": decision.allowed,
                "require_confirmation": decision.require_confirmation,
            }
        )
        return state

    def confirmation_node(self, state: AgentState) -> AgentState:
        plan = state["plan"]
        message = state["message"]
        if plan is None or message is None or plan.tool_name is None:
            state["confirmation_status"] = "cancelled"
            return state
        task_no = self.confirmation_manager.create_pending_task(
            msg_id=message.msg_id,
            conversation_id=message.conversation_id,
            sender_staff_id=message.sender_staff_id or "",
            intent=plan.intent,
            tool_name=plan.tool_name,
            tool_args=plan.tool_args,
            risk_level=plan.risk_level,
            now=datetime.now(timezone.utc),
        )
        state["task_no"] = task_no
        state["confirmation_status"] = "pending"
        if message.is_group_chat:
            state["final_reply"] = f"该操作需要确认。群聊请 @机器人 回复：确认 {task_no}"
        else:
            state["final_reply"] = f"该操作需要确认。请回复：确认 {task_no}"
        state["actions"] = [
            ActionDirective(
                action="SESSION_REPLY",
                message_type="text",
                content=state["final_reply"],
            )
        ]
        state["audit_events"].append({"event": "confirmation.pending", "task_no": task_no})
        return state

    def execute_tool_node(self, state: AgentState) -> AgentState:
        decision = state["policy_decision"]
        plan = state["plan"]
        if decision is None or not decision.allowed:
            state["error_code"] = "POLICY_NOT_ALLOWED"
            state["error_message"] = "策略未允许工具执行"
            return state
        if plan is None or plan.tool_name is None:
            state["error_code"] = "TOOL_INPUT_MISSING"
            state["error_message"] = "缺少工具名称"
            return state
        message = state.get("message")
        try:
            state["tool_result"] = self.tool_registry.execute(
                plan.tool_name,
                decision.sanitized_tool_args,
                context={
                    "thread_id": state["thread_id"],
                    "msg_id": getattr(message, "msg_id", None),
                    "message_text": getattr(message, "text_content", None),
                    "user_id": state.get("user_id"),
                    "sender_staff_id": getattr(message, "sender_staff_id", None),
                    "sender_nick": getattr(message, "sender_nick", None),
                    "conversation_id": state.get("conversation_id"),
                    "conversation_type": state.get("conversation_type"),
                    "conversation_title": state.get("conversation_title"),
                    "open_conversation_id": state.get("open_conversation_id"),
                    "group_settings": state.get("group_settings", {}),
                    "dingtalk_attachments": state.get("dingtalk_attachments", []),
                    "message_attachments": state.get("message_attachments", []),
                    "available_tools": state.get("available_tools", []),
                    "memory_context": self._memory_context_for_tool(state),
                    "memory_service": self.memory_service,
                    "confirmation_manager": self.confirmation_manager,
                    "raw_payload": message.safe_raw_payload() if message is not None else {},
                },
            )
        except Exception as exc:
            message = state.get("message")
            logger.exception(
                "tool execution failed: tool=%s msg_id=%s conversation_id=%s",
                plan.tool_name,
                getattr(message, "msg_id", None),
                state.get("conversation_id"),
            )
            state["tool_result"] = ToolResult(
                ok=False,
                tool_name=plan.tool_name,
                message="工具执行失败",
                error_code="TOOL_EXECUTION_ERROR",
                data={"error": str(exc)},
            )
        state["audit_events"].append({"event": "tool.executed", "tool_name": plan.tool_name})
        return state

    def summarize_node(self, state: AgentState) -> AgentState:
        result = state.get("tool_result")
        if result is None:
            return state
        state["final_reply"] = result.message
        state["audit_events"].append({"event": "result.summarized"})
        return state

    def decide_actions_node(self, state: AgentState) -> AgentState:
        plan = state.get("plan")
        decision = state.get("policy_decision")
        if state.get("actions"):
            return state
        if state.get("error_code"):
            content = "处理失败，请稍后重试。"
            message_type = "text"
        elif decision is not None and not decision.allowed:
            content = f"已拒绝：{decision.reason}"
            message_type = "text"
        elif plan is not None and plan.intent in {
            "chat",
            "ask_clarification",
            "reject",
            "no_action",
        }:
            content = plan.reply_text or state.get("final_reply") or "已收到。"
            message_type = plan.response_format
        else:
            content = state.get("final_reply") or "已完成。"
            message_type = plan.response_format if plan is not None else "text"

        state["final_reply"] = content
        suggested_actions = self._suggested_actions(state)
        if suggested_actions:
            state["actions"] = suggested_actions
        else:
            response_target = self._response_target(state)
            message_type = self._response_format(state, message_type)
            state["actions"] = [self._reply_action(state, content, message_type, response_target)]
        state["audit_events"].append({"event": "actions.decided"})
        return state

    def send_actions_node(self, state: AgentState) -> AgentState:
        actions = state.get("actions", [])
        try:
            state["sent_actions"] = self.action_executor.execute(actions, state)
            success = not any(
                isinstance(result, dict) and result.get("ok") is False
                for result in state["sent_actions"]
            )
        except Exception as exc:
            state["error_code"] = getattr(exc, "code", "ACTION_SEND_FAILED")
            state["error_message"] = "钉钉动作发送失败"
            state["sent_actions"] = [self._failed_action_result(exc)]
            fallback_result = self._send_failure_fallback(state, exc)
            if fallback_result is not None:
                state["sent_actions"].append(fallback_result)
            success = False
        state["audit_events"].append(
            {"event": "actions.sent", "count": len(actions), "success": success}
        )
        if self.memory_service is not None:
            state["memory_write_decision"] = self.memory_service.record_turn(state)
            state["audit_events"].append(
                {
                    "event": "memory.recorded",
                    "short_term": state["memory_write_decision"].short_term_written,
                    "long_term": state["memory_write_decision"].long_term_written,
                    "skipped_reason": state["memory_write_decision"].skipped_reason,
                }
            )
        return state

    def audit_node(self, state: AgentState) -> AgentState:
        state["audit_events"].append({"event": "audit.persisted"})
        return state

    def error_node(self, state: AgentState) -> AgentState:
        state["final_reply"] = "处理失败，请稍后重试。"
        state["actions"] = [
            ActionDirective(
                action="SESSION_REPLY",
                message_type="text",
                content=state["final_reply"],
            )
        ]
        state["audit_events"].append({"event": "error.handled", "code": state.get("error_code")})
        return state

    def _tool_config_for_reply(self, state: AgentState):
        plan = state.get("plan")
        if (
            not isinstance(plan, PlanResponse)
            or plan.tool_name is None
            or state.get("tool_result") is None
        ):
            return None
        return self.tool_registry.get_tool(plan.tool_name)

    def _response_target(self, state: AgentState) -> str:
        tool = self._tool_config_for_reply(state)
        if tool is not None and tool.response_target:
            return tool.response_target
        plan = state.get("plan")
        return plan.response_target if isinstance(plan, PlanResponse) else "current_session"

    def _response_format(self, state: AgentState, fallback: str) -> str:
        tool = self._tool_config_for_reply(state)
        if tool is not None and tool.response_format:
            return tool.response_format
        return fallback

    @staticmethod
    def _suggested_actions(state: AgentState) -> list[ActionDirective]:
        result = state.get("tool_result")
        if result is None:
            return []
        return result.suggested_actions

    @staticmethod
    def _memory_context_for_tool(state: AgentState) -> dict[str, Any]:
        context = state.get("memory_context")
        if context is not None and hasattr(context, "to_prompt_dict"):
            return context.to_prompt_dict()
        return {}

    @staticmethod
    def _failed_action_result(exc: Exception) -> dict[str, Any]:
        return {
            "ok": False,
            "code": getattr(exc, "code", "ACTION_SEND_FAILED"),
            "message": getattr(exc, "message", str(exc)),
            "details": getattr(exc, "details", {}),
        }

    def _send_failure_fallback(
        self,
        state: AgentState,
        exc: Exception,
    ) -> dict[str, Any] | None:
        if not state.get("session_webhook"):
            return None
        reason = getattr(exc, "message", str(exc)) or "钉钉动作发送失败"
        fallback_action = ActionDirective(
            action="SESSION_REPLY",
            message_type="text",
            content=f"消息发送失败：{reason}",
        )
        try:
            return {
                "fallback": True,
                "result": self.action_executor.execute([fallback_action], state),
            }
        except Exception as fallback_exc:
            return {
                "fallback": True,
                "ok": False,
                "code": getattr(fallback_exc, "code", "ACTION_FALLBACK_FAILED"),
                "message": getattr(fallback_exc, "message", str(fallback_exc)),
            }

    @staticmethod
    def _reply_action(
        state: AgentState,
        content: str,
        message_type: str,
        response_target: str,
    ) -> ActionDirective:
        if response_target == "none":
            return ActionDirective(
                action="NO_ACTION",
                message_type="text",
                content=content,
            )
        if response_target == "group" and state.get("conversation_type") == "2":
            return ActionDirective(
                action="SESSION_REPLY",
                message_type=message_type,
                content=content,
                at_user_ids=[state["user_id"]] if state.get("user_id") else [],
            )
        if response_target == "group" and state.get("open_conversation_id"):
            return ActionDirective(
                action="GROUP_PUSH",
                message_type=message_type,
                target_conversation_id=state.get("open_conversation_id"),
                content=content,
            )
        if response_target == "group":
            return ActionDirective(
                action="SESSION_REPLY",
                message_type=message_type,
                content=content,
            )
        if response_target == "private":
            return ActionDirective(
                action="PRIVATE_REPLY",
                message_type=message_type,
                target_user_id=state.get("user_id"),
                content=content,
            )
        return ActionDirective(
            action="SESSION_REPLY",
            message_type=message_type,
            content=content,
        )
