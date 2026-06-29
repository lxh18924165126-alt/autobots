from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.agent.orchestrator import AgentOrchestrator
from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.llm.schemas import PlanResponse
from app.storage.db import get_engine
from app.storage.repositories import PmgoTaskRequestRepository, TaskRepository
from app.tools.registry import ToolRegistry
from app.tools.schemas import ActionDirective, ToolResult


class FakePlanner:
    def __init__(self, plan: PlanResponse) -> None:
        self.response = plan
        self.calls = 0

    def plan(self, *, text, available_tools):
        self.calls += 1
        return self.response


class QueuePlanner:
    def __init__(self, plans: list[PlanResponse]) -> None:
        self.plans = plans
        self.memory_contexts = []

    def plan(self, *, text, available_tools, memory_context=None):
        self.memory_contexts.append(memory_context)
        return self.plans.pop(0)


class RecordingActionExecutor:
    def __init__(self) -> None:
        self.actions = []

    def execute(self, actions, state):
        self.actions.extend(actions)
        return [{"dry_run": True, "action": action.action} for action in actions]


class FailingFileActionExecutor:
    def __init__(self) -> None:
        self.actions = []

    def execute(self, actions, state):
        self.actions.extend(actions)
        if any(action.action == "SEND_FILE_TO_GROUP" for action in actions):
            raise RuntimeError("media upload 404")
        return [{"dry_run": True, "action": action.action} for action in actions]


def _message(text="@机器人 查一下系统状态", **overrides):
    payload = {
        "msgId": "msg-1",
        "conversationId": "example_conversation_id",
        "conversationType": "2",
        "senderStaffId": "example_userid",
        "isInAtList": True,
        "sessionWebhook": "https://example.invalid/session-token",
        "sessionWebhookExpiredTime": 1710000000000,
        "msgtype": "text",
        "text": {"content": text},
    }
    payload.update(overrides)
    return DingTalkIncomingMessage.model_validate(payload)


def _orchestrator(tmp_path, plan):
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path),
        database_url=f"sqlite:///{tmp_path / 'agent.db'}",
    )
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    action_executor = RecordingActionExecutor()
    orchestrator = AgentOrchestrator(
        settings=settings,
        tool_registry=registry,
        planner=FakePlanner(plan),
        action_executor=action_executor,
    )
    return orchestrator, action_executor


def _small_talk_plan(message: str = "你好"):
    return PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="闲聊",
        tool_name="small_talk_chat",
        tool_args={"message": message},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="普通对话",
    )


def test_orchestrator_injects_same_group_user_short_term_memory(tmp_path):
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path),
        database_url=f"sqlite:///{tmp_path / 'agent.db'}",
        memory_enabled=True,
        memory_short_term_enabled=True,
        memory_long_term_provider="none",
    )
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    planner = QueuePlanner(
        [_small_talk_plan("我喜欢 Markdown"), _small_talk_plan("我刚才说了什么")]
    )
    action_executor = RecordingActionExecutor()
    orchestrator = AgentOrchestrator(
        settings=settings,
        tool_registry=registry,
        planner=planner,
        action_executor=action_executor,
    )

    def fake_small_talk(args, context, _settings):
        if "刚才" in args["message"]:
            assert "Markdown" in str(context["memory_context"])
            return ToolResult(
                ok=True,
                tool_name="small_talk_chat",
                message="你刚才说你喜欢 Markdown。",
            )
        return ToolResult(ok=True, tool_name="small_talk_chat", message="已记录 Markdown 偏好。")

    orchestrator.tool_registry.python_tools["small_talk_chat"] = fake_small_talk

    orchestrator.invoke(_message("@机器人 我喜欢 Markdown", msgId="msg-memory-1"))
    state = orchestrator.invoke(_message("@机器人 我刚才说了什么", msgId="msg-memory-2"))

    assert planner.memory_contexts[0].short_term_turns == []
    assert "Markdown" in str(planner.memory_contexts[1].to_prompt_dict())
    assert state["final_reply"] == "你刚才说你喜欢 Markdown。"


def test_forget_current_memory_deletes_only_current_partition_and_is_not_rewritten(tmp_path):
    remember_plan = _small_talk_plan("我喜欢 Markdown")
    forget_plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="清除当前记忆",
        tool_name="forget_current_memory",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="用户要求忘掉当前会话自己的记忆",
    )
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path),
        database_url=f"sqlite:///{tmp_path / 'agent.db'}",
        memory_enabled=True,
        memory_short_term_enabled=True,
        memory_long_term_provider="none",
    )
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    planner = QueuePlanner([remember_plan, forget_plan])
    orchestrator = AgentOrchestrator(
        settings=settings,
        tool_registry=registry,
        planner=planner,
        action_executor=RecordingActionExecutor(),
    )
    orchestrator.tool_registry.python_tools["small_talk_chat"] = (
        lambda _args, _context, _settings: ToolResult(
            ok=True,
            tool_name="small_talk_chat",
            message="已记录 Markdown 偏好。",
        )
    )

    first_message = _message("@机器人 我喜欢 Markdown", msgId="msg-memory-1")
    orchestrator.invoke(first_message)
    before_forget = orchestrator.memory_service.load_context(
        first_message,
        thread_id="example_conversation_id:example_userid",
    )
    assert len(before_forget.short_term_turns) == 1

    forget_state = orchestrator.invoke(
        _message("@机器人 忘掉当前会话我的记忆", msgId="msg-memory-2")
    )
    after_forget = orchestrator.memory_service.load_context(
        first_message,
        thread_id="example_conversation_id:example_userid",
    )

    assert forget_state["tool_result"].tool_name == "forget_current_memory"
    assert "已清除当前会话" in forget_state["final_reply"]
    assert after_forget.short_term_turns == []


def test_orchestrator_unrecognized_plan_runs_small_talk_tool_through_policy(tmp_path):
    plan = PlanResponse(
        intent="ask_clarification",
        confidence=0.9,
        user_message_summary="需要澄清",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text="请补充更明确的指令。",
        reasoning_summary="指令不明确",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    def fake_small_talk(args, context, _settings):
        return ToolResult(
            ok=True,
            tool_name="small_talk_chat",
            message=f"闲聊兜底：{args['message']} / {context['thread_id']}",
        )

    orchestrator.tool_registry.python_tools["small_talk_chat"] = fake_small_talk

    state = orchestrator.invoke(_message("@机器人 处理一下"))

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "small_talk_chat"
    assert state["policy_decision"].allowed is True
    assert state["tool_result"].tool_name == "small_talk_chat"
    assert state["final_reply"].startswith("闲聊兜底：@机器人 处理一下")
    assert state["actions"][0].action == "SESSION_REPLY"
    assert action_executor.actions[0].content == state["final_reply"]
    assert state["audit_events"][-1]["event"] == "audit.persisted"


def test_orchestrator_chat_plan_runs_small_talk_tool_through_policy(tmp_path):
    plan = PlanResponse(
        intent="chat",
        confidence=0.9,
        user_message_summary="问候",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="普通聊天",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    def fake_small_talk(args, context, _settings):
        return ToolResult(
            ok=True,
            tool_name="small_talk_chat",
            message=f"闲聊回复：{args['message']} / {context['thread_id']}",
        )

    orchestrator.tool_registry.python_tools["small_talk_chat"] = fake_small_talk

    state = orchestrator.invoke(_message("@机器人 你好"))

    assert state["policy_decision"].allowed is True
    assert state["tool_result"].tool_name == "small_talk_chat"
    assert state["tool_result"].ok is True
    assert state["final_reply"].startswith("闲聊回复：@机器人 你好")
    assert state["actions"][0].action == "SESSION_REPLY"
    assert action_executor.actions[0].content == state["final_reply"]


def test_orchestrator_run_tool_executes_after_policy_and_summarizes(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="查询系统状态",
        tool_name="system_status",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="用户要查询系统状态",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)

    state = orchestrator.invoke(_message())

    assert state["policy_decision"].allowed is True
    assert state["tool_result"].ok is True
    assert state["actions"][0].message_type == "markdown"
    assert "系统状态查询完成" in state["final_reply"]


def test_orchestrator_passes_available_tools_to_skill_intro_tool(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="介绍机器人能力",
        tool_name="introduce_robot_skills",
        tool_args={"message": "你会什么"},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="用户想了解机器人能力",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    def fake_intro(args, context, _settings):
        tool_names = [tool["name"] for tool in context["available_tools"]]
        return ToolResult(
            ok=True,
            tool_name="introduce_robot_skills",
            message=f"技能介绍：{args['message']}；可用工具：{','.join(tool_names)}",
        )

    orchestrator.tool_registry.python_tools["introduce_robot_skills"] = fake_intro

    state = orchestrator.invoke(_message("@机器人 你会什么"))

    assert state["policy_decision"].allowed is True
    assert state["tool_result"].tool_name == "introduce_robot_skills"
    assert "system_status" in state["final_reply"]
    assert "introduce_robot_skills" in state["final_reply"]
    assert state["actions"][0].action == "SESSION_REPLY"
    assert action_executor.actions[0].content == state["final_reply"]


def test_orchestrator_uses_tool_configured_private_reply_target(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="测试私聊工具",
        tool_name="test_private_reply",
        tool_args={"message": "私聊一下"},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="用户要测试私聊工具",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)

    state = orchestrator.invoke(_message("@机器人 测试私聊工具"))

    assert state["tool_result"].ok is True
    assert state["actions"][0].action == "PRIVATE_REPLY"
    assert state["actions"][0].target_user_id == "example_userid"
    assert "私聊一下" in state["actions"][0].content


def test_orchestrator_uses_session_reply_for_group_tool_target_in_group_chat(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="测试群聊工具",
        tool_name="test_group_reply",
        tool_args={"message": "发群里"},
        risk_level="L0",
        need_confirmation=False,
        response_target="private",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="用户要测试群聊工具",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)

    state = orchestrator.invoke(_message("@机器人 测试群聊工具"))

    assert state["session_webhook"] == "https://example.invalid/session-token"
    assert state["tool_result"].ok is True
    assert state["actions"][0].action == "SESSION_REPLY"
    assert state["actions"][0].message_type == "text"
    assert "发群里" in state["actions"][0].content


def test_orchestrator_uses_tool_suggested_file_action(tmp_path):
    demo_file = tmp_path / "demo-files" / "6c6ee6a5a15ac0a5188b1b3e82c5d737.png"
    demo_file.parent.mkdir(parents=True)
    demo_file.write_bytes(b"png")
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="发送群文件",
        tool_name="send_demo_group_file",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="group",
        response_format="text",
        reply_text=None,
        reasoning_summary="用户要发送测试文件到群聊",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    orchestrator.policy_guard.policy.group_settings["example_conversation_id"][
        "open_conversation_id"
    ] = "open-cid"
    orchestrator.policy_guard.policy.users["example_userid"]["allowed_tools"].append(
        "send_demo_group_file"
    )
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "send_demo_group_file"
    )

    state = orchestrator.invoke(_message("@机器人 发送测试文件到群聊"))

    assert state["tool_result"].ok is True
    assert state["actions"][0].action == "SEND_FILE_TO_GROUP"
    assert state["actions"][0].target_conversation_id == "open-cid"
    assert state["actions"][0].file_type == "png"


def test_orchestrator_sends_middleware_installer_summary_and_download_link(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="发送中间件平台安装包",
        tool_name="send_middleware_installer_package",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="group",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="用户要发送中间件平台安装包",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    def fake_tool(_args, _context, _settings):
        return ToolResult(
            ok=True,
            tool_name="send_middleware_installer_package",
            message="已生成中间件平台安装包下载链接和改动简介。",
            suggested_actions=[
                ActionDirective(
                    action="GROUP_PUSH",
                    message_type="markdown",
                    target_conversation_id="open-cid",
                    title="中间件平台安装包",
                    content=(
                        "## 中间件平台安装包\n\n"
                        "- 下载链接：http://example/downloads/1\n\n"
                        "### 改动简介\n\n"
                        "- 修复表达式识别"
                    ),
                ),
            ],
        )

    orchestrator.tool_registry.python_tools["send_middleware_installer_package"] = fake_tool
    orchestrator.policy_guard.policy.group_settings["example_conversation_id"][
        "open_conversation_id"
    ] = "open-cid"

    state = orchestrator.invoke(_message("@机器人 发送中间件平台安装包"))

    assert state["policy_decision"].allowed is True
    assert state["tool_result"].ok is True
    assert [action.action for action in state["actions"]] == ["GROUP_PUSH"]
    assert action_executor.actions[0].message_type == "markdown"
    assert "改动简介" in action_executor.actions[0].content
    assert "下载链接" in action_executor.actions[0].content


def test_orchestrator_sends_parameterized_platform_installer_download_link(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="发送参数化平台安装包",
        tool_name="send_parameterized_platform_installer_package",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="group",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="用户要发送参数化平台安装包",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    def fake_tool(_args, _context, _settings):
        return ToolResult(
            ok=True,
            tool_name="send_parameterized_platform_installer_package",
            message="已生成参数化平台安装包下载链接和改动简介。",
            suggested_actions=[
                ActionDirective(
                    action="GROUP_PUSH",
                    message_type="markdown",
                    target_conversation_id="open-cid",
                    title="参数化平台安装包",
                    content=(
                        "## 参数化平台安装包\n\n"
                        "- 下载链接：http://example/downloads/2\n\n"
                        "### 改动简介\n\n"
                        "- 优化参数配置"
                    ),
                ),
            ],
        )

    orchestrator.tool_registry.python_tools[
        "send_parameterized_platform_installer_package"
    ] = fake_tool
    orchestrator.policy_guard.policy.group_settings["example_conversation_id"][
        "open_conversation_id"
    ] = "open-cid"

    state = orchestrator.invoke(_message("@机器人 发送参数化平台安装包"))

    assert state["policy_decision"].allowed is True
    assert state["tool_result"].ok is True
    assert [action.action for action in state["actions"]] == ["GROUP_PUSH"]
    assert action_executor.actions[0].message_type == "markdown"
    assert "参数化平台安装包" in action_executor.actions[0].content
    assert "下载链接" in action_executor.actions[0].content


def test_orchestrator_falls_back_to_session_reply_when_file_send_fails(tmp_path):
    demo_file = tmp_path / "demo-files" / "6c6ee6a5a15ac0a5188b1b3e82c5d737.png"
    demo_file.parent.mkdir(parents=True)
    demo_file.write_bytes(b"png")
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="发送群文件",
        tool_name="send_demo_group_file",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="group",
        response_format="text",
        reply_text=None,
        reasoning_summary="用户要发送测试文件到群聊",
    )
    settings = Settings(
        _env_file=None,
        workspace_dir=str(tmp_path),
        database_url=f"sqlite:///{tmp_path / 'agent.db'}",
    )
    registry = ToolRegistry.from_config_file(Path("config/tools.yaml"), settings=settings)
    action_executor = FailingFileActionExecutor()
    orchestrator = AgentOrchestrator(
        settings=settings,
        tool_registry=registry,
        planner=FakePlanner(plan),
        action_executor=action_executor,
    )
    orchestrator.policy_guard.policy.group_settings["example_conversation_id"][
        "open_conversation_id"
    ] = "open-cid"
    orchestrator.policy_guard.policy.users["example_userid"]["allowed_tools"].append(
        "send_demo_group_file"
    )
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "send_demo_group_file"
    )

    state = orchestrator.invoke(_message("@机器人 发送测试文件到群聊"))

    assert state["error_code"] == "ACTION_SEND_FAILED"
    assert action_executor.actions[0].action == "SEND_FILE_TO_GROUP"
    assert action_executor.actions[1].action == "SESSION_REPLY"
    assert action_executor.actions[1].content == "消息发送失败：media upload 404"
    assert state["sent_actions"][0]["ok"] is False
    assert state["sent_actions"][1]["fallback"] is True


def test_orchestrator_low_confidence_falls_back_to_small_talk_tool(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.5,
        user_message_summary="不明确",
        tool_name="system_status",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="置信度低",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)

    def fake_small_talk(args, context, _settings):
        return ToolResult(
            ok=True,
            tool_name="small_talk_chat",
            message=f"低置信度兜底：{args['message']} / {context['thread_id']}",
        )

    orchestrator.tool_registry.python_tools["small_talk_chat"] = fake_small_talk

    state = orchestrator.invoke(_message("@机器人 处理一下"))

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "small_talk_chat"
    assert state["policy_decision"].allowed is True
    assert state["tool_result"].tool_name == "small_talk_chat"
    assert state["actions"][0].content.startswith("低置信度兜底：@机器人 处理一下")


def test_orchestrator_high_risk_tool_creates_pending_confirmation(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="重启服务",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        need_confirmation=True,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="高风险操作",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    tool = orchestrator.tool_registry.tools["restart_windows_service"]
    tool.enabled = True
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "restart_windows_service"
    )

    state = orchestrator.invoke(_message("@机器人 重启 Spooler"))

    assert state["need_confirmation"] is True
    assert state["task_no"].startswith("task-")
    assert "群聊请 @机器人 回复：确认" in state["actions"][0].content
    assert state["tool_result"] is None


def test_orchestrator_approval_todo_executes_without_pending_confirmation(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="创建工作待办",
        tool_name="create_private_approval_todo",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="current_session",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="用户要求创建工作待办",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    captured_context = {}

    def fake_approval_todo_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="create_private_approval_todo",
            message="已创建 1 个工作待办：私聊审批测试",
        )

    orchestrator.tool_registry.python_tools["create_private_approval_todo"] = (
        fake_approval_todo_tool
    )

    state = orchestrator.invoke(_message("@机器人 创建工作待办", senderNick="申请人"))

    assert state["policy_decision"].allowed is True
    assert state["policy_decision"].require_confirmation is False
    assert state["need_confirmation"] is False
    assert state["task_no"] is None
    assert state["tool_result"].ok is True
    assert state["final_reply"] == "已创建 1 个工作待办：私聊审批测试"
    assert captured_context["user_id"] == "example_userid"
    assert captured_context["msg_id"] == "msg-1"
    assert captured_context["sender_staff_id"] == "example_userid"
    assert captured_context["sender_nick"] == "申请人"
    assert "确认 task-" not in action_executor.actions[-1].content


def test_orchestrator_routes_private_activation_request_when_planner_misses(tmp_path):
    plan = PlanResponse(
        intent="no_action",
        confidence=0.95,
        user_message_summary="收到激活码请求但未选择工具",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text="已收到。",
        reasoning_summary="错误地当作普通消息",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)
    captured_context = {}

    def fake_activation_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="apply_activation_code",
            message="已收到激活码申请，已通知示例审批人 A审批。",
        )

    orchestrator.tool_registry.python_tools["apply_activation_code"] = fake_activation_tool

    state = orchestrator.invoke(
        _message(
            "给我来个中间件激活码",
            conversationId="private-cid-1",
            conversationType="1",
            senderStaffId="example_userid",
        )
    )

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "apply_activation_code"
    assert state["policy_decision"].allowed is True
    assert captured_context["conversation_type"] == "1"
    assert captured_context["open_conversation_id"] is None
    assert state["final_reply"] == "已收到激活码申请，已通知示例审批人 A审批。"
    assert action_executor.actions[-1].content == state["final_reply"]


def test_orchestrator_routes_explicit_pmgo_task_request_and_passes_conversation_title(tmp_path):
    plan = PlanResponse(
        intent="no_action",
        confidence=0.95,
        user_message_summary="收到任务创建请求但未选择工具",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text="已收到。",
        reasoning_summary="错误地当作普通消息",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    captured_context = {}

    def fake_pmgo_task_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="create_pmgo_task",
            message="任务创建成功：TASK-2001 请创建导出任务",
        )

    orchestrator.tool_registry.python_tools["create_pmgo_task"] = fake_pmgo_task_tool

    state = orchestrator.invoke(
        _message(
            "@机器人 请创建研发效能平台导出任务",
            conversationTitle="研发效能平台项目群",
        )
    )

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "create_pmgo_task"
    assert state["policy_decision"].allowed is True
    assert captured_context["conversation_title"] == "研发效能平台项目群"
    assert state["tool_result"].tool_name == "create_pmgo_task"


def test_orchestrator_routes_explicit_pmgo_batch_task_request_before_single_task(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="误判为单条建单",
        tool_name="create_pmgo_task",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="current_session",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="没有识别出批量拆分",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    captured_context = {}

    def fake_pmgo_batch_task_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="create_pmgo_task_batch",
            message="请确认是否创建以下 2 条 PMGO 任务",
        )

    orchestrator.tool_registry.python_tools["create_pmgo_task_batch"] = fake_pmgo_batch_task_tool

    state = orchestrator.invoke(
        _message(
            "@机器人 批量创建任务：\n1. 导出报表支持筛选\n2. 登录失败提示优化",
            msgId="msg-pmgo-batch-route",
            conversationTitle="研发效能平台项目群",
        )
    )

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "create_pmgo_task_batch"
    assert state["policy_decision"].allowed is True
    assert captured_context["msg_id"] == "msg-pmgo-batch-route"
    assert state["tool_result"].tool_name == "create_pmgo_task_batch"


def test_orchestrator_overrides_file_plan_for_private_pmgo_task_request(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="误判为发送文件",
        tool_name="send_demo_group_file",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="group",
        response_format="text",
        reply_text=None,
        reasoning_summary="错误地把需求创建识别为文件发送",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    captured_context = {}

    def fake_pmgo_task_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="create_pmgo_task",
            message="任务创建成功：TASK-2001 中间件增加一条需求，支持排队机制",
        )

    orchestrator.tool_registry.python_tools["create_pmgo_task"] = fake_pmgo_task_tool

    state = orchestrator.invoke(
        _message(
            "中间件增加一条需求，支持排队机制",
            conversationId="private-cid-1",
            conversationType="1",
            senderStaffId="example_approver_userid_b",
            senderNick="示例审批人 B",
        )
    )

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "create_pmgo_task"
    assert state["policy_decision"].allowed is True
    assert captured_context["conversation_type"] == "1"
    assert captured_context["sender_staff_id"] == "example_approver_userid_b"
    assert state["tool_result"].tool_name == "create_pmgo_task"


def test_orchestrator_continues_pmgo_pending_project_answer_without_replanning(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="误判为发送中间件平台安装包",
        tool_name="send_middleware_installer_package",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="group",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="错误地把项目名补充识别为安装包请求",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    planner = orchestrator.planner
    captured_context = {}

    engine = get_engine(orchestrator.settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        PmgoTaskRequestRepository(session).create_request(
            msg_id="msg-original-task",
            conversation_id="private-cid-1",
            conversation_type="1",
            sender_staff_id="example_approver_userid_b",
            sender_nick="示例审批人 B",
            source_message_text="中间件增加一条需求，支持排队机制",
            normalized_title="中间件增加一条需求，支持排队机制",
            project_id=None,
            project_name=None,
            status="WAITING_PROJECT",
            clarification_key="private-cid-1:example_approver_userid_b",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )

    def fake_pmgo_task_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="create_pmgo_task",
            message="任务创建成功：TASK-2001 中间件增加一条需求，支持排队机制",
        )

    def fake_installer_tool(_args, _context, _settings):
        return ToolResult(
            ok=True,
            tool_name="send_middleware_installer_package",
            message="错误发送了中间件平台安装包。",
        )

    orchestrator.tool_registry.python_tools["create_pmgo_task"] = fake_pmgo_task_tool
    orchestrator.tool_registry.python_tools["send_middleware_installer_package"] = (
        fake_installer_tool
    )

    state = orchestrator.invoke(
        _message(
            "中间件平台",
            msgId="msg-project-answer",
            conversationId="private-cid-1",
            conversationType="1",
            senderStaffId="example_approver_userid_b",
            senderNick="示例审批人 B",
        )
    )

    assert planner.calls == 0
    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "create_pmgo_task"
    assert state["policy_decision"].allowed is True
    assert captured_context["msg_id"] == "msg-project-answer"
    assert captured_context["message_text"] == "中间件平台"
    assert state["tool_result"].tool_name == "create_pmgo_task"


def test_orchestrator_does_not_treat_full_pmgo_request_as_pending_project_answer(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="误判为发送中间件平台安装包",
        tool_name="send_middleware_installer_package",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="group",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="错误地把重复建单请求识别为安装包请求",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    planner = orchestrator.planner
    captured_context = {}

    engine = get_engine(orchestrator.settings.database_url)
    with PmgoTaskRequestRepository.session_scope(engine) as session:
        PmgoTaskRequestRepository(session).create_request(
            msg_id="msg-original-task",
            conversation_id="private-cid-1",
            conversation_type="1",
            sender_staff_id="example_approver_userid_b",
            sender_nick="示例审批人 B",
            source_message_text="中间件增加一条需求，支持排队机制",
            normalized_title="中间件增加一条需求，支持排队机制",
            project_id=None,
            project_name=None,
            status="WAITING_PROJECT",
            clarification_key="private-cid-1:example_approver_userid_b",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
        )

    def fake_pmgo_task_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=False,
            tool_name="create_pmgo_task",
            message="我还没识别出所属项目，请补充项目名称；如果仍无法识别，我会先放入未知产品项目。",
            error_code="PMGO_PROJECT_NEEDS_CLARIFICATION",
        )

    orchestrator.tool_registry.python_tools["create_pmgo_task"] = fake_pmgo_task_tool

    state = orchestrator.invoke(
        _message(
            "中间件增加一条需求，支持排队机制",
            msgId="msg-repeated-task",
            conversationId="private-cid-1",
            conversationType="1",
            senderStaffId="example_approver_userid_b",
            senderNick="示例审批人 B",
        )
    )

    assert planner.calls == 1
    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "create_pmgo_task"
    assert state["policy_decision"].allowed is True
    assert captured_context["msg_id"] == "msg-repeated-task"
    assert captured_context["message_text"] == "中间件增加一条需求，支持排队机制"
    assert state["tool_result"].error_code == "PMGO_PROJECT_NEEDS_CLARIFICATION"


def test_orchestrator_overrides_installer_plan_for_activation_request(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="误判为发送参数化平台安装包",
        tool_name="send_parameterized_platform_installer_package",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="group",
        response_format="markdown",
        reply_text=None,
        reasoning_summary="错误地把参数化激活码识别为安装包",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)

    def fake_activation_tool(_args, _context, _settings):
        return ToolResult(
            ok=True,
            tool_name="apply_activation_code",
            message="已收到激活码申请，已通知示例审批人 A审批。",
        )

    def fake_installer_tool(_args, _context, _settings):
        return ToolResult(
            ok=True,
            tool_name="send_parameterized_platform_installer_package",
            message="错误发送了参数化平台安装包。",
        )

    orchestrator.tool_registry.python_tools["apply_activation_code"] = fake_activation_tool
    orchestrator.tool_registry.python_tools[
        "send_parameterized_platform_installer_package"
    ] = fake_installer_tool

    state = orchestrator.invoke(_message("@机器人 来个参数化激活码"))

    assert state["plan"].intent == "run_tool"
    assert state["plan"].tool_name == "apply_activation_code"
    assert state["tool_result"].tool_name == "apply_activation_code"
    assert state["final_reply"] == "已收到激活码申请，已通知示例审批人 A审批。"
    assert action_executor.actions[-1].content == state["final_reply"]


def test_orchestrator_passes_group_settings_to_activation_tool(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="申请激活码",
        tool_name="apply_activation_code",
        tool_args={},
        risk_level="L1",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="用户申请激活码",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    orchestrator.policy.group_settings["example_conversation_id"]["member_user_ids"] = [
        "huang-bin"
    ]
    captured_context = {}

    def fake_activation_tool(_args, context, _settings):
        captured_context.update(context)
        return ToolResult(
            ok=True,
            tool_name="apply_activation_code",
            message="已收到激活码申请，已通知示例审批人 A审批。",
        )

    orchestrator.tool_registry.python_tools["apply_activation_code"] = fake_activation_tool

    orchestrator.invoke(_message("@机器人 申请项目A激活码", isInAtList=True))

    assert captured_context["group_settings"]["member_user_ids"] == ["huang-bin"]


def test_orchestrator_does_not_force_activation_tool_for_process_question(tmp_path):
    plan = PlanResponse(
        intent="chat",
        confidence=0.95,
        user_message_summary="询问激活码申请流程",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="普通咨询",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)

    def fake_small_talk(args, context, _settings):
        return ToolResult(
            ok=True,
            tool_name="small_talk_chat",
            message=f"咨询回复：{args['message']} / {context['thread_id']}",
        )

    orchestrator.tool_registry.python_tools["small_talk_chat"] = fake_small_talk

    state = orchestrator.invoke(
        _message(
            "激活码申请流程是什么",
            conversationId="private-cid-1",
            conversationType="1",
            senderStaffId="example_userid",
        )
    )

    assert state["plan"].tool_name == "small_talk_chat"
    assert state["tool_result"].tool_name == "small_talk_chat"
    assert "咨询回复" in state["final_reply"]


def test_orchestrator_does_not_force_activation_tool_for_how_to_apply_question(tmp_path):
    plan = PlanResponse(
        intent="chat",
        confidence=0.95,
        user_message_summary="询问怎么申请授权码",
        tool_args={},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="普通咨询",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)

    def fake_small_talk(args, context, _settings):
        return ToolResult(
            ok=True,
            tool_name="small_talk_chat",
            message=f"咨询回复：{args['message']} / {context['thread_id']}",
        )

    orchestrator.tool_registry.python_tools["small_talk_chat"] = fake_small_talk

    state = orchestrator.invoke(
        _message(
            "怎么申请授权码",
            conversationId="private-cid-1",
            conversationType="1",
            senderStaffId="example_userid",
        )
    )

    assert state["plan"].tool_name == "small_talk_chat"
    assert state["tool_result"].tool_name == "small_talk_chat"
    assert "咨询回复" in state["final_reply"]


def test_orchestrator_confirmation_message_executes_confirmed_tool(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="重启服务",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        need_confirmation=True,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="高风险操作",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)
    tool = orchestrator.tool_registry.tools["restart_windows_service"]
    tool.enabled = True
    tool.type = "python_function"
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "restart_windows_service"
    )
    orchestrator.tool_registry.python_tools["restart_windows_service"] = (
        lambda args, _context, _settings: ToolResult(
            ok=True,
            tool_name="restart_windows_service",
            message=f"已重启服务：{args['service_name']}",
        )
    )
    pending_state = orchestrator.invoke(_message("@机器人 重启 Spooler"))

    confirmed_state = orchestrator.handle_confirmation_message(
        _message(f"确认 {pending_state['task_no']}", msgId="msg-confirm-1")
    )

    assert confirmed_state is not None
    assert confirmed_state["confirmation_status"] == "confirmed"
    assert confirmed_state["policy_decision"].allowed is True
    assert confirmed_state["policy_decision"].require_confirmation is False
    assert confirmed_state["tool_result"].ok is True
    assert confirmed_state["final_reply"] == "已重启服务：Spooler"
    assert action_executor.actions[-1].content == "已重启服务：Spooler"
    engine = get_engine(orchestrator.settings.database_url)
    with TaskRepository.session_scope(engine) as session:
        task = TaskRepository(session).get_by_task_no(pending_state["task_no"])
        assert task.status == "COMPLETED"
        assert task.result_json["ok"] is True


def test_orchestrator_confirmation_message_accepts_group_at_prefix(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="重启服务",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        need_confirmation=True,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="高风险操作",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    tool = orchestrator.tool_registry.tools["restart_windows_service"]
    tool.enabled = True
    tool.type = "python_function"
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "restart_windows_service"
    )
    orchestrator.tool_registry.python_tools["restart_windows_service"] = (
        lambda args, _context, _settings: ToolResult(
            ok=True,
            tool_name="restart_windows_service",
            message=f"已重启服务：{args['service_name']}",
        )
    )
    pending_state = orchestrator.invoke(_message("@机器人 重启 Spooler"))

    confirmed_state = orchestrator.handle_confirmation_message(
        _message(f"@机器人 确认 {pending_state['task_no']}", msgId="msg-confirm-at-1")
    )

    assert confirmed_state is not None
    assert confirmed_state["confirmation_status"] == "confirmed"
    assert confirmed_state["tool_result"].ok is True


def test_orchestrator_short_confirmation_message_executes_unique_pending_tool(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="重启服务",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        need_confirmation=True,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="高风险操作",
    )
    orchestrator, _action_executor = _orchestrator(tmp_path, plan)
    tool = orchestrator.tool_registry.tools["restart_windows_service"]
    tool.enabled = True
    tool.type = "python_function"
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "restart_windows_service"
    )
    orchestrator.tool_registry.python_tools["restart_windows_service"] = (
        lambda args, _context, _settings: ToolResult(
            ok=True,
            tool_name="restart_windows_service",
            message=f"已重启服务：{args['service_name']}",
        )
    )
    pending_state = orchestrator.invoke(_message("@机器人 重启 Spooler"))

    confirmed_state = orchestrator.handle_confirmation_message(
        _message("@机器人 确认", msgId="msg-confirm-short-1")
    )

    assert confirmed_state is not None
    assert confirmed_state["task_no"] == pending_state["task_no"]
    assert confirmed_state["confirmation_status"] == "confirmed"
    assert confirmed_state["tool_result"].ok is True
    assert confirmed_state["final_reply"] == "已重启服务：Spooler"


def test_orchestrator_confirmation_cancel_sends_reply_without_planning(tmp_path):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="重启服务",
        tool_name="restart_windows_service",
        tool_args={"service_name": "Spooler"},
        risk_level="L3",
        need_confirmation=True,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="高风险操作",
    )
    orchestrator, action_executor = _orchestrator(tmp_path, plan)
    tool = orchestrator.tool_registry.tools["restart_windows_service"]
    tool.enabled = True
    orchestrator.policy_guard.policy.groups["example_conversation_id"]["allowed_tools"].append(
        "restart_windows_service"
    )
    pending_state = orchestrator.invoke(_message("@机器人 重启 Spooler"))

    cancelled_state = orchestrator.handle_confirmation_message(
        _message(f"取消 {pending_state['task_no']}", msgId="msg-cancel-1")
    )

    assert cancelled_state is not None
    assert cancelled_state["confirmation_status"] == "cancelled"
    assert cancelled_state["tool_result"] is None
    assert cancelled_state["final_reply"] == "已取消任务"
    assert action_executor.actions[-1].content == "已取消任务"
