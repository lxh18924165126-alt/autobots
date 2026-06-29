日志与脱敏要求：
1. 使用标准 logging 或 structlog，任选一种，但保持简单。
2. 日志中必须记录：
   - msgId
   - task_no
   - thread_id
   - senderStaffId
   - conversationId
   - intent
   - tool_name
   - policy decision
   - action type
   - LangGraph node name
   - duration_ms
3. 日志不得记录：
   - appSecret
   - accessToken
   - 完整 sessionWebhook
   - 文件内容
   - Windows 命令敏感输出
4. 实现 app/core/redaction.py：
   - redact_token()
   - redact_url_query()
   - redact_secret_fields()
   - redact_text()

错误处理要求：
1. 定义业务异常基类 BotError。
2. 定义：
   - ConfigError
   - DingTalkSignatureError
   - DingTalkApiError
   - LLMError
   - LLMParseError
   - PolicyDeniedError
   - ToolExecutionError
   - AgentGraphError
3. API 层捕获异常，不向用户暴露堆栈。
4. 返回给钉钉 HTTP 永远尽量 200，避免重复推送；但 /debug 接口可以返回 4xx/5xx。
5. LangGraph error_node 必须把错误转换成安全回复和 audit event。

测试要求：
必须写 pytest 单元测试，且 pytest 能跑通。
至少覆盖：
1. test_signature.py
   - 正确签名通过
   - 错误签名失败
   - timestamp 超过 1 小时失败
2. test_llm_json_utils.py
   - 纯 JSON 解析
   - 带 <think> 标签的 JSON 解析
   - JSON 前后有噪音时能 extract
   - 非法 JSON 抛错
3. test_policy_guard.py
   - 未注册工具拒绝
   - disabled 工具拒绝
   - L4 拒绝
   - L3 要求确认
   - 群白名单生效
   - 默认用户获得 `small_talk_chat` 授权时允许执行
   - 默认用户获得 `introduce_robot_skills` 授权时允许执行
   - 未授权用户、禁用工具或显式禁用群仍会被拒绝
4. test_tool_registry.py
   - 加载 tools.yaml
   - list_tools_for_prompt 不泄露 command_template
   - `small_talk_chat` 在工具摘要中可见，risk 为 L0，`response_target=current_session`
   - `small_talk_chat` 的 `args_schema.message.required=true`
   - `introduce_robot_skills` 在工具摘要中可见，risk 为 L0，`response_target=current_session`
   - `introduce_robot_skills` 的 `args_schema.message.required=false`
5. test_middleware_installer_tool.py
   - `send_middleware_installer_package` 从中间件 `Output` 选择最新安装包
   - `send_parameterized_platform_installer_package` 从 `E:\code\example-parameterized-platform\SwParaPlatform2\installer\Output` 选择最新安装包
   - 两个工具都以最新安装包打包时间为锚点，读取打包时间往前 7 天到打包时间之间的 git 日志，并生成包含改动简介和 `/downloads/{file_id}` 下载页链接的 Markdown
   - `git log` 失败或超时时，两个工具仍注册安装包并生成下载页链接，Markdown 中用可读 fallback 说明 git 日志暂不可用
   - 缺少 `openConversationId` 时允许生成当前 `sessionWebhook` 的 `SESSION_REPLY`
6. test_download_hosting.py
   - 下载托管允许 `INSTALLER_BUILD_WORKING_DIR/Output` 和 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`
   - 路径越界、文件缺失或非白名单根目录文件被拒绝
7. test_windows_command.py
   - 参数正则通过
   - 参数包含 & 或 | 被拒绝
   - shell=False
8. test_dingtalk_sender_payloads.py
   - text payload 正确
   - markdown payload 正确
   - private batchSend payload 中 msgParam 是 JSON 字符串
   - file payload 使用 sampleFile
9. test_callback_flow.py
   - 非 @ 群消息不调用 LangGraph
   - 空文本回复提示
   - 重复 msgId 去重
   - 文本消息进入 AgentOrchestrator
10. test_token_cache.py
   - token 缓存
   - 过期刷新
   - 获取失败抛异常
11. test_langgraph_state.py
   - AgentState 初始化
   - thread_id 生成正确
   - state 不包含敏感字段
12. test_langgraph_routing.py
   - run_tool intent 路由到 policy
   - chat intent 在 plan_node 被规范化为 `small_talk_chat` 工具调用后，沿 run_tool 路由进入 policy
   - 技能介绍问题由 Planner 选择 `introduce_robot_skills` 后，沿 run_tool 路由进入 policy
   - denied policy 路由到 decide_actions
   - allowed policy 路由到 execute_tool
   - require_confirmation 路由到 confirmation
13. test_langgraph_orchestrator.py
   - mock LLM 返回 chat，必须规范化为 `small_talk_chat`，经过 PolicyGuard 和 execute_tool_node 后生成 SESSION_REPLY
   - mock LLM 返回 run_tool + `introduce_robot_skills`，必须经过 PolicyGuard 和 execute_tool_node 后生成 SESSION_REPLY
   - mock LLM 返回 run_tool + system_status，必须经过 PolicyGuard 和 execute_tool_node
   - mock LLM 返回 restart_windows_service，因 disabled 或高风险要求确认，不得执行命令
   - mock DingTalkActionExecutor dry-run，不访问公网
14. test_small_talk_tool.py
   - `small_talk_chat` 使用 `settings.ollama_chat_model` 对应的小模型客户端生成非结构化闲聊回复
   - 调用 LLM 时 `format_schema=None`
   - system prompt 包含闲聊边界、不要执行工具、不要编造工具结果等约束
   - Ollama 调用失败时返回安全 fallback，不向用户暴露异常堆栈
15. test_small_talk_tool.py
   - `introduce_robot_skills` 使用 `settings.ollama_chat_model` 对应的小模型客户端生成非结构化中文技能介绍
   - 工具输入只包含当前上下文可暴露给 Planner 的 `available_tools` 摘要过滤 `small_talk_chat` 后的结果和用户问题，不包含 `command_template`、secret、token、webhook、内部路径、未授权工具或闲聊工具
   - 调用 LLM 时 `format_schema=None`
   - system prompt 包含只基于工具摘要介绍能力、不要编造工具、不要声称执行工具、不要输出敏感信息等约束
   - Ollama 调用失败时返回安全 fallback，可用过滤 `small_talk_chat` 后的工具摘要本地模板生成简短列表，不向用户暴露异常堆栈
   - 即使 `small_talk_chat` 对当前用户和群可用，技能介绍的 LLM 输入、fallback 列表和最终回复也不得包含 `small_talk_chat` 或“闲聊回复工具”等介绍内容
