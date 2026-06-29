from app.core.config import Settings
from app.dingtalk.models import DingTalkIncomingMessage
from app.llm.schemas import PlanResponse
from app.policy.models import PolicyDecision
from app.storage.db import init_database
from app.tools.schemas import ToolResult


def _message(**overrides):
    payload = {
        "msgId": "msg-1",
        "conversationId": "group-a",
        "conversationType": "2",
        "conversationTitle": "测试群A",
        "senderStaffId": "user-1",
        "senderNick": "张三",
        "isInAtList": True,
        "msgtype": "text",
        "text": {"content": "@机器人 记住我喜欢 Markdown"},
    }
    payload.update(overrides)
    return DingTalkIncomingMessage.model_validate(payload)


class FakeLongTermProvider:
    def __init__(self, results=None):
        self.results = results or []
        self.search_calls = []
        self.add_calls = []
        self.delete_calls = []

    def search(self, *, query, scope, top_k):
        self.search_calls.append({"query": query, "scope": scope, "top_k": top_k})
        return self.results

    def add(self, *, messages, scope, metadata):
        self.add_calls.append({"messages": messages, "scope": scope, "metadata": metadata})
        return {"ok": True}

    def delete_scope(self, *, scope):
        self.delete_calls.append({"scope": scope})
        return {"ok": True}


def _settings(tmp_path, **overrides):
    values = {
        "_env_file": None,
        "database_url": f"sqlite:///{tmp_path / 'memory.db'}",
        "workspace_dir": str(tmp_path / "workspace"),
        "memory_enabled": True,
        "memory_short_term_enabled": True,
        "memory_long_term_provider": "none",
        "memory_max_context_turns": 3,
        "memory_top_k": 2,
    }
    values.update(overrides)
    return Settings(**values)


def _state(message, *, final_reply="好的，我记住了。", tool_name="small_talk_chat"):
    plan = PlanResponse(
        intent="run_tool",
        confidence=0.95,
        user_message_summary="用户表达偏好",
        tool_name=tool_name,
        tool_args={"message": message.text_content},
        risk_level="L0",
        need_confirmation=False,
        response_target="current_session",
        response_format="text",
        reply_text=None,
        reasoning_summary="普通记忆相关对话",
    )
    return {
        "message": message,
        "thread_id": f"{message.conversation_id}:{message.sender_staff_id}",
        "conversation_id": message.conversation_id,
        "conversation_type": message.conversation_type,
        "user_id": message.sender_staff_id,
        "text": message.text_content,
        "plan": plan,
        "policy_decision": PolicyDecision(
            allowed=True,
            reason="允许执行",
            require_confirmation=False,
            sanitized_tool_args=plan.tool_args,
        ),
        "tool_result": ToolResult(
            ok=True,
            tool_name=tool_name,
            message=final_reply,
        ),
        "final_reply": final_reply,
        "audit_events": [],
    }


def test_memory_scope_is_isolated_by_group_and_user(tmp_path):
    from app.agent.memory import MemoryService

    service = MemoryService(settings=_settings(tmp_path))

    group_a_user_2 = service.build_scope(
        _message(conversationId="group-a", senderStaffId="user-2"),
        thread_id="group-a:user-2",
    )
    group_a_user_3 = service.build_scope(
        _message(conversationId="group-a", senderStaffId="user-3"),
        thread_id="group-a:user-3",
    )
    group_b_user_2 = service.build_scope(
        _message(conversationId="group-b", senderStaffId="user-2"),
        thread_id="group-b:user-2",
    )
    private_user_2 = service.build_scope(
        _message(conversationId="private-user-2", conversationType="1", senderStaffId="user-2"),
        thread_id="user-2",
    )

    assert group_a_user_2.user_id == "dingtalk:g:group-a:u:user-2"
    assert group_a_user_3.user_id == "dingtalk:g:group-a:u:user-3"
    assert group_b_user_2.user_id == "dingtalk:g:group-b:u:user-2"
    assert private_user_2.user_id == "dingtalk:private:u:user-2"
    assert len(
        {
            group_a_user_2.user_id,
            group_a_user_3.user_id,
            group_b_user_2.user_id,
            private_user_2.user_id,
        }
    ) == 4


def test_short_term_memory_reads_only_same_group_user_scope(tmp_path):
    from app.agent.memory import MemoryService

    settings = _settings(tmp_path)
    init_database(settings)
    service = MemoryService(settings=settings)

    first = _message(
        msgId="msg-a-u2-1",
        conversationId="group-a",
        senderStaffId="user-2",
        text={"content": "@机器人 我喜欢 Markdown"},
    )
    other_user = _message(
        msgId="msg-a-u3-1",
        conversationId="group-a",
        senderStaffId="user-3",
        text={"content": "@机器人 我喜欢 Excel"},
    )
    other_group = _message(
        msgId="msg-b-u2-1",
        conversationId="group-b",
        senderStaffId="user-2",
        text={"content": "@机器人 我喜欢 PDF"},
    )
    service.record_turn(_state(first, final_reply="已记录 Markdown 偏好"))
    service.record_turn(_state(other_user, final_reply="已记录 Excel 偏好"))
    service.record_turn(_state(other_group, final_reply="已记录 PDF 偏好"))

    current = _message(
        msgId="msg-a-u2-2",
        conversationId="group-a",
        senderStaffId="user-2",
        text={"content": "@机器人 我刚才说我喜欢什么？"},
    )
    context = service.load_context(current, thread_id="group-a:user-2")

    assert context.short_term_turns == [
        {
            "user_text": "@机器人 我喜欢 Markdown",
            "assistant_text": "已记录 Markdown 偏好",
            "tool_name": "small_talk_chat",
        }
    ]
    rendered = context.to_prompt_dict()
    assert "Markdown" in str(rendered)
    assert "Excel" not in str(rendered)
    assert "PDF" not in str(rendered)


def test_long_term_provider_uses_combined_user_and_agent_scope(tmp_path):
    from app.agent.memory import MemoryService

    provider = FakeLongTermProvider(results=["用户偏好 Markdown"])
    settings = _settings(tmp_path, memory_long_term_provider="mem0")
    service = MemoryService(settings=settings, long_term_provider=provider)
    message = _message(conversationId="group-a", senderStaffId="user-2")

    context = service.load_context(message, thread_id="group-a:user-2")
    service.record_turn(_state(message))
    service.delete_scope(message, thread_id="group-a:user-2")

    assert context.long_term_memories == ["用户偏好 Markdown"]
    assert provider.search_calls[0]["scope"].user_id == "dingtalk:g:group-a:u:user-2"
    assert provider.search_calls[0]["scope"].agent_id == "dingtalk-local-llm-agent-bot"
    assert provider.add_calls[0]["scope"].user_id == "dingtalk:g:group-a:u:user-2"
    assert provider.add_calls[0]["scope"].agent_id == "dingtalk-local-llm-agent-bot"
    assert provider.delete_calls[0]["scope"].user_id == "dingtalk:g:group-a:u:user-2"
    assert provider.delete_calls[0]["scope"].agent_id == "dingtalk-local-llm-agent-bot"


def test_sensitive_and_high_risk_turns_do_not_write_long_term_memory(tmp_path):
    from app.agent.memory import MemoryService

    provider = FakeLongTermProvider()
    settings = _settings(tmp_path, memory_long_term_provider="mem0")
    service = MemoryService(settings=settings, long_term_provider=provider)
    message = _message(text={"content": "@机器人 申请激活码 token=secret"})

    activation_state = _state(
        message,
        final_reply="激活码 ABCD-1234 已私聊发送",
        tool_name="apply_activation_code",
    )
    activation_state["plan"] = activation_state["plan"].model_copy(
        update={"tool_name": "apply_activation_code", "risk_level": "L1"}
    )
    high_risk_state = _state(message, final_reply="已重启服务", tool_name="restart_windows_service")
    high_risk_state["plan"] = high_risk_state["plan"].model_copy(
        update={"tool_name": "restart_windows_service", "risk_level": "L3"}
    )
    denied_state = _state(message, final_reply="已拒绝", tool_name="system_status")
    denied_state["policy_decision"] = PolicyDecision(
        allowed=False,
        reason="拒绝",
        require_confirmation=False,
        sanitized_tool_args={},
    )

    service.record_turn(activation_state)
    service.record_turn(high_risk_state)
    service.record_turn(denied_state)

    assert provider.add_calls == []


def test_mem0_provider_passes_filters_for_search_add_and_delete():
    from app.agent.memory import Mem0LongTermMemoryProvider, MemoryScope

    class FakeMem0Client:
        def __init__(self):
            self.calls = []

        def search(self, *, query, filters, top_k):
            self.calls.append(("search", query, filters, top_k))
            return {"results": [{"memory": "用户偏好 Markdown"}]}

        def add(self, *, messages, user_id, agent_id, run_id, metadata):
            self.calls.append(("add", messages, user_id, agent_id, run_id, metadata))
            return {"ok": True}

        def delete_all(self, *, user_id, agent_id, run_id):
            self.calls.append(("delete_all", user_id, agent_id, run_id))
            return {"ok": True}

    client = FakeMem0Client()
    provider = Mem0LongTermMemoryProvider(client=client)
    scope = MemoryScope(
        user_id="dingtalk:g:group-a:u:user-2",
        agent_id="dingtalk-local-llm-agent-bot",
        run_id="group-a:user-2",
        conversation_id="group-a",
        sender_staff_id="user-2",
    )

    assert provider.search(query="偏好", scope=scope, top_k=2) == ["用户偏好 Markdown"]
    provider.add(
        messages=[{"role": "user", "content": "我喜欢 Markdown"}],
        scope=scope,
        metadata={},
    )
    provider.delete_scope(scope=scope)

    assert client.calls[0] == (
        "search",
        "偏好",
        {
            "AND": [
                {"user_id": "dingtalk:g:group-a:u:user-2"},
                {"agent_id": "dingtalk-local-llm-agent-bot"},
            ]
        },
        2,
    )
    assert client.calls[1][2:5] == (
        "dingtalk:g:group-a:u:user-2",
        "dingtalk-local-llm-agent-bot",
        "group-a:user-2",
    )
    assert client.calls[2] == (
        "delete_all",
        "dingtalk:g:group-a:u:user-2",
        "dingtalk-local-llm-agent-bot",
        "group-a:user-2",
    )
