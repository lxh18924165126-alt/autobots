LangGraph 设计要求：

1. 在 app/agent/graph.py 中实现 AgentGraphFactory。
2. 必须使用：
   from langgraph.graph import StateGraph, START, END
3. 编译图时支持 checkpointer：
   - LANGGRAPH_CHECKPOINT_MODE=memory 时使用 MemorySaver
   - LANGGRAPH_CHECKPOINT_MODE=sqlite 时尝试使用 SqliteSaver 或 AsyncSqliteSaver
   - 如果 sqlite checkpointer API 不兼容，必须有清晰 fallback 和 TODO
4. 必须定义节点：
   - load_context_node
   - plan_node
   - policy_node
   - confirmation_node
   - execute_tool_node
   - summarize_node
   - decide_actions_node
   - send_actions_node
   - audit_node
   - error_node
5. 必须定义条件边：
   - plan_node 后：
     - plan_node 先将 intent == "chat" 规范化为 intent == "run_tool"、tool_name == "small_talk_chat"
     - intent in ["ask_clarification", "reject", "no_action"] -> decide_actions_node
     - intent == "run_tool" -> policy_node
     - plan parse failed -> error_node
   - policy_node 后：
     - denied -> decide_actions_node
     - require_confirmation -> confirmation_node
     - allowed -> execute_tool_node
   - confirmation_node 后：
     - pending -> send_actions_node
     - confirmed -> execute_tool_node
     - cancelled -> send_actions_node
   - execute_tool_node -> summarize_node
   - summarize_node -> decide_actions_node
   - decide_actions_node -> send_actions_node
   - send_actions_node -> audit_node
   - audit_node -> END
   - error_node -> audit_node
6. LangGraph 节点只做编排，不允许在节点里写散乱的钉钉 HTTP 请求逻辑；钉钉发送必须调用 DingTalkActionExecutor。
7. ToolExecutor 只能被 execute_tool_node 调用，并且 execute_tool_node 必须检查 policy_decision.allowed；`small_talk_chat` 和 `introduce_robot_skills` 也不例外，不能在 decide_actions_node 中直接调用 Ollama 生成回复。
8. plan_node 只能调用 LLMPlanner，不允许执行工具。
9. send_actions_node 在测试模式或缺少真实 sessionWebhook 时必须 dry-run，不得访问钉钉公网 API。
10. AgentOrchestrator 必须提供：
    - invoke(message: DingTalkIncomingMessage) -> AgentState
    - ainvoke(message: DingTalkIncomingMessage) -> AgentState，可选
    - build_thread_id(message) -> str
11. 调用 graph.invoke 时必须传 config：
    {
      "configurable": {
        "thread_id": thread_id
      }
    }
12. tests/test_langgraph_routing.py 必须验证条件边逻辑；chat intent 的工具化由 plan_node 规范化用例覆盖，规范化后的 run_tool 再进入 policy/execute 工具链；技能介绍问题应由 Planner 选择 `introduce_robot_skills` 后沿 run_tool 路由进入 policy。
13. tests/test_langgraph_orchestrator.py 必须 mock LLMClient、ToolRegistry、DingTalkActionExecutor，验证完整工作流，并覆盖 chat intent 通过 `small_talk_chat` 经过 PolicyGuard 后生成 `SESSION_REPLY`，以及技能介绍问题通过 `introduce_robot_skills` 经过 PolicyGuard 后生成 `SESSION_REPLY`。
