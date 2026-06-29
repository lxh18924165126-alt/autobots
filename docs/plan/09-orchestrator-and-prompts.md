AgentOrchestrator 工作流：
1. 接收 DingTalkIncomingMessage。
2. 构造初始 AgentState：
   - user_id = senderStaffId
   - conversation_id
   - conversation_type
   - conversation_title
   - text_content
   - thread_id
   - available_tools，来自 ToolRegistry + PolicyLoader 过滤后的工具列表
3. 调用 LangGraph compiled graph。
4. LangGraph plan_node 调用 LLMPlanner.plan(context)。
5. 如果 confidence < 0.6：
   - 不执行工具
   - 生成 ask_clarification 类型 action
6. 如果 intent == "chat"：
   - 不直接生成最终闲聊回复
   - 将 plan 规范化为调用低风险 Python 工具 `small_talk_chat`
   - tool_args 至少包含 `message = text_content`
   - 继续进入 `PolicyGuard.evaluate()`，允许后再由 ToolExecutor 调用本地 Ollama 小模型生成回复
   - 工具结果再进入 summarize / decide_actions，默认生成当前会话 `SESSION_REPLY`
7. 如果 intent == "ask_clarification"：
   - 回复 reply_text
8. 如果 intent == "reject"：
   - 回复拒绝原因
9. 如果 intent == "run_tool"，或 intent == "chat" 被规范化为 `small_talk_chat`：
   - 确认 tool_name 存在
   - 调用 PolicyGuard.evaluate()
   - 如果 denied，生成拒绝回复 action
   - 如果 require_confirmation，创建 pending task，回复确认文本，例如：
     “该操作需要确认。请回复：确认 <task_no>”
   - 如果允许，调用 ToolExecutor
   - 将 ToolResult 交给 LLMPlanner.summarize() 或本地 summarizer 生成 Markdown 回复
   - 根据 plan.response_target 和 tool_result.suggested_actions 决定钉钉动作
   - 如果工具定义包含 response_target / response_format，工具执行后的默认回复目标和格式应优先采用工具配置；LLM plan 只作为无工具级配置时的默认建议
   - demo 工具 `test_private_reply` 应生成 `PRIVATE_REPLY`；`test_group_reply` 应生成当前群聊的 `SESSION_REPLY`，并优先使用 `sessionWebhook`，不得把 `conversationId` 当作 `openConversationId`
10. 所有步骤写 audit log；闲聊和技能介绍也必须记录 plan、policy、tool.executed、result.summarized、action 和最终 audit 持久化事件。
11. 工具执行失败时，不要暴露堆栈给用户，只返回可读错误。

LLM Prompt 要求：
在 app/llm/prompts.py 中定义 system prompt，内容包括：
1. 你是企业内部钉钉机器人的意图规划器。
2. 你只能输出 JSON，必须符合 schema。
3. 你不能执行工具，不能编造工具执行结果。
4. 你只能从 available_tools 中选择工具。
5. 涉及 Windows 命令、服务重启、配置修改、删除文件、发送文件、群发消息、私聊敏感信息等操作时，提高 risk_level，并设置 need_confirmation=true。
6. 如果用户只是问候、闲聊、感谢、寒暄，或没有表达调用业务工具的明确意图，选择 `small_talk_chat`；可以输出 `intent=chat` 并由 Orchestrator 规范化，也可以直接输出 `intent=run_tool`、`tool_name=small_talk_chat`、`risk_level=L0`。
7. 如果用户询问机器人会什么、有哪些工具/技能、能做什么、可以帮忙处理哪些事项，选择 `introduce_robot_skills`，`risk_level=L0`，`tool_args.message` 使用用户原始问题或清洗后的问题文本。
8. 如果用户指令不清楚，intent=ask_clarification。
9. 如果用户要求执行任意 shell、删除系统文件、绕过权限、查看密钥、读取敏感配置，intent=reject，risk_level=L4。
10. 默认 response_target：
   - 普通查询：current_session
   - 用户要求“私聊我”：private
   - 用户要求“发群里”：group
   - 敏感结果：private
11. 输出字段必须完整。
12. 不要输出 Markdown 包裹，不要输出解释文本，只输出 JSON。

ToolDefinition 与动作决策补充：
1. ToolDefinition 可以声明 response_target: current_session / private / group / none。
2. ToolDefinition 可以声明 response_format: text / markdown。
3. ToolRegistry 暴露给 Planner 的工具摘要可包含上述回复元信息，但不得泄露 command_template、secret、token、完整 webhook 或内部路径；`introduce_robot_skills` 只能读取同一份 `available_tools` 摘要来组织介绍，并且生成介绍前必须从该摘要中过滤 `small_talk_chat`，不得额外读取未暴露工具、配置原文或内部执行细节，也不得向用户暴露或介绍闲聊工具。
4. decide_actions_node 的目标选择建议顺序：
   - 明确的 tool_result.suggested_actions
   - 工具定义中的 response_target / response_format
   - plan.response_target / plan.response_format
   - 安全默认值 current_session / text
5. group 目标只有在明确需要主动群发且存在 `openConversationId` 映射时才走 `GROUP_PUSH`；当前群聊内即时回复应走 `SESSION_REPLY`。

