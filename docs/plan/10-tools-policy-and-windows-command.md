ToolRegistry 要求：
1. 启动时读取 config/tools.yaml。
2. 注册内置 Python 工具：
   - system_status
   - small_talk_chat
   - introduce_robot_skills
   - generate_text_report
3. 注册 Windows command 工具：
   - windows_service_status
   - restart_windows_service，默认 enabled=false
4. 工具必须有：
   - name
   - description
   - type
   - risk_level
   - enabled
   - timeout_seconds
   - args_schema
   - response_target，可选，默认 current_session
   - response_format，可选，默认 text
   - allow_any_group，可选，默认 false
5. ToolRegistry 提供：
   - list_tools_for_prompt()
   - get_tool(name)
   - validate_args(name, args)
   - execute(name, args, context)
6. list_tools_for_prompt 不允许泄露 command_template，只暴露工具名、描述、参数 schema、风险等级。

WindowsCommandExecutor 要求：
1. 严禁 shell=True。
2. 使用 subprocess.run(args_list, shell=False, capture_output=True, text=True, timeout=...)
3. 命令只能来自 command_template。
4. 参数替换只能替换 {{param}} 占位符。
5. 参数必须先通过 args_schema 的 regex 校验。
6. 禁止参数包含：
   &, |, ;, `, $, >, <, newline, carriage return
7. stdout/stderr 长度限制，默认最多 4000 字符。
8. 输出返回前脱敏。
9. 非 Windows 环境下测试不要失败；如果 platform.system() != "Windows"，返回明确错误或用 mock。
10. restart_windows_service 默认 disabled=true，不允许测试里真正重启服务。

内置工具要求：
1. system_status
   - 使用 psutil 返回 CPU、内存、磁盘、启动时间
   - risk L0
2. small_talk_chat
   - 中文描述为“闲聊回复工具”
   - 当 Planner 判断用户只是问候、闲聊、感谢、寒暄，或没有表达调用业务工具的明确意图时使用
   - 使用 `settings.ollama_chat_model` 对应的本地 Ollama 小模型生成自然语言回复
   - 参数 schema 至少包含必填 `message: string`
   - 调用 LLM 时不传 structured output schema，不解析 Plan，不允许自动 tool calling
   - system prompt 必须约束模型不要执行工具、不要编造工具执行结果、不要输出敏感信息
   - 模型不可用或调用失败时返回安全 fallback 文案，例如“暂时没法闲聊，请稍后再试”
   - risk L0，`response_target=current_session`，`response_format=text`
   - 不读写文件、不访问除本地 Ollama 外的外部网络、不发送钉钉动作；最终动作仍由 Orchestrator 统一决定
3. introduce_robot_skills
   - 中文描述为“技能介绍工具”
   - 当 Planner 判断用户询问机器人会什么、有哪些工具/技能、能做什么、可以帮忙处理哪些事项时使用
   - 参数 schema 可包含可选 `message: string`
   - 工具执行时读取当前 AgentState 中已过滤、可暴露给 Planner 的 `available_tools` 摘要，并在生成介绍前过滤掉 `small_talk_chat`；不得直接读取完整 `config/tools.yaml`、`command_template`、secret、token、webhook、内部路径或未授权工具，也不得向用户暴露或介绍闲聊工具
   - 使用 `settings.ollama_chat_model` 对应的本地 Ollama 小模型生成简短中文介绍，优先按“我可以帮你做这些事”组织，不承诺执行当前用户未获授权的工具
   - 调用 LLM 时不传 structured output schema，不解析 Plan，不允许自动 tool calling
   - system prompt 必须约束模型只基于传入工具摘要介绍能力、不要编造不存在的工具、不要输出敏感信息、不要声称已经执行工具
   - 模型不可用或调用失败时返回安全 fallback 文案，可基于过滤 `small_talk_chat` 后的 `available_tools` 名称和描述用本地模板生成简短列表
   - risk L0，`response_target=current_session`，`response_format=text`
   - 不读写文件、不访问除本地 Ollama 外的外部网络、不发送钉钉动作；最终动作仍由 Orchestrator 统一决定
4. windows_service_status
   - 查询服务状态
   - risk L0
5. generate_text_report
   - 在 WORKSPACE_DIR/reports 下生成 txt 文件
   - 文件名安全清洗
   - risk L1
   - 返回 GeneratedFile
6. local_http_call 示例工具
   - 预留，但默认 disabled
   - 只允许调用配置中的 localhost / 127.0.0.1 / 内网白名单 URL
7. test_private_reply / test_group_reply
   - 最小钉钉机器人交互 demo 工具
   - risk L0
   - 不访问外部网络、不读取敏感配置、不写真实用户或群 ID
   - 通过工具定义的 response_target / response_format 驱动执行后的私聊或当前群聊回复
8. send_middleware_installer_package
   - 中文描述为“发送中间件平台安装包”
   - 从 `settings.installer_build_working_dir / Output` 中选择最新的 `*.exe`、`*.msi` 或 `*.zip`
   - 以最新安装包打包时间为锚点，计算打包时间往前 7 天到打包时间的范围，并执行 `git -c safe.directory=settings.installer_build_git_repo_dir -C settings.installer_build_git_repo_dir log --since ... --until ... --pretty=format:%h\t%ad\t%s`
   - 当 `settings.installer_build_git_executable` 为默认 `git.exe` 且服务进程 `PATH` 找不到 Git 时，应自动尝试常见 Windows Git 绝对路径，如 `C:\Program Files\Git\cmd\git.exe`
   - `git log` 读取失败或超时时，Markdown 中使用可读 fallback 说明 git 日志暂不可用，不能阻断安装包下载文件注册或下载链接发送
   - 通过 `app.llm.git_summary.GitLogSummarizer` 复用 OllamaClient / LLMChatClient 生成 Markdown 改动简介
   - LLM 摘要失败时，用提交标题列表作为 fallback，不能阻断安装包发送流程
   - 调用下载托管服务注册最新安装包，生成 `PUBLIC_BASE_URL/downloads/{file_id}` 下载页 URL；同一安装包版本重复注册时必须沿用同一 URL
   - 不把源安装包复制到 `WORKSPACE_DIR`，不封装 zip，不拆分分卷，不走钉钉媒体上传，也不生成 `SEND_FILE_TO_GROUP`
   - 下载页展示安装包名称、打包时间、下载次数和下载按钮；点击下载文件时递增下载次数
   - 工具结果建议发送 Markdown，内容包含改动简介和下载链接；存在 `openConversationId` 映射时可走 `GROUP_PUSH`，没有映射时降级为当前 `sessionWebhook` 的 `SESSION_REPLY`
   - risk L1，`allow_any_group=true`，但仍受用户授权、群 enabled 状态、风险等级、参数清洗、审计日志和 installer Output 路径校验约束
9. send_parameterized_platform_installer_package
   - 中文描述为“发送参数化平台安装包下载链接”
   - 从 `settings.parameterized_platform_build_working_dir / Output` 中选择最新的 `*.exe`、`*.msi` 或 `*.zip`
   - 默认路径为 `E:\code\example-parameterized-platform\SwParaPlatform2\installer\Output`
   - 以最新安装包打包时间为锚点，计算打包时间往前 7 天到打包时间的范围，并执行 `git -c safe.directory=settings.parameterized_platform_build_git_repo_dir -C settings.parameterized_platform_build_git_repo_dir log --since ... --until ... --pretty=format:%h\t%ad\t%s`
   - 默认 git 仓库目录为 `E:\code\example-parameterized-platform`
   - 当 `settings.parameterized_platform_build_git_executable` 为默认 `git.exe` 且服务进程 `PATH` 找不到 Git 时，应自动尝试常见 Windows Git 绝对路径，如 `C:\Program Files\Git\cmd\git.exe`
   - `git log` 读取失败或超时时，Markdown 中使用可读 fallback 说明 git 日志暂不可用，不能阻断安装包下载文件注册或下载链接发送
   - 通过 `app.llm.git_summary.GitLogSummarizer` 复用 OllamaClient / LLMChatClient 生成 Markdown 改动简介
   - LLM 摘要失败时，用提交标题列表作为 fallback，不能阻断安装包发送流程
   - 调用下载托管服务注册最新安装包，生成 `PUBLIC_BASE_URL/downloads/{file_id}` 下载页 URL；同一安装包版本重复注册时必须沿用同一 URL
   - 下载托管白名单根目录必须同时包含中间件 `INSTALLER_BUILD_WORKING_DIR/Output` 和参数化平台 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`，实际文件不得越界到项目根目录或用户输入路径
   - 不把源安装包复制到 `WORKSPACE_DIR`，不封装 zip，不拆分分卷，不走钉钉媒体上传，也不生成 `SEND_FILE_TO_GROUP`
   - 下载页展示安装包名称、打包时间、下载次数和下载按钮；点击下载文件时递增下载次数
   - 工具结果建议发送 Markdown，内容包含改动简介和下载链接；存在 `openConversationId` 映射时可走 `GROUP_PUSH`，没有映射时降级为当前 `sessionWebhook` 的 `SESSION_REPLY`
   - risk L1，`allow_any_group=true`，允许任意群触发，但仍受用户授权、显式禁用群、风险等级、参数清洗、审计日志和 installer Output 路径校验约束

PolicyGuard 要求：
1. 检查 tool 是否存在、enabled。
2. 检查 group 是否启用。
3. 如果 SECURITY_REQUIRE_GROUP_WHITELIST=true，群聊必须在 groups.yaml 中。
4. 检查 user roles / allowed_tools。
5. risk L4 直接拒绝。
6. risk L3 必须确认。
7. requires_confirmation=true 必须确认。
8. 私聊发送敏感信息需要确认或至少记录审计。
9. 文件发送只允许 WORKSPACE_DIR 下的文件。
10. 文件扩展名必须在 allowlist。
11. tool_args 经过 sanitize 后再进入 ToolExecutor。
12. PolicyGuard 的结果必须可测试。
13. PolicyGuard 必须是 LangGraph policy_node 唯一入口，不允许 execute_tool_node 绕过。
14. `allow_any_group=true` 的工具可以在未知群通过群白名单检查，但不能绕过以下约束：
   - `config/groups.yaml` 中显式 `enabled=false` 的群仍必须拒绝
   - 用户仍必须通过具体用户策略或 `users."*"` 获得该工具授权
   - 风险等级、二次确认、工具 enabled、参数清洗和审计日志仍照常生效
   - 真正的文件群发仍必须依赖 `conversationId -> openConversationId` 映射，缺少映射时返回明确错误，不得把普通 `conversationId` 当作 `openConversationId`
   - `send_middleware_installer_package` 和 `send_parameterized_platform_installer_package` 不属于文件群发；它们只能发送 Markdown 下载链接，缺少 `openConversationId` 时允许使用当前 `sessionWebhook` 回复
15. `ToolRegistry.list_tools_for_prompt()` 不得向 Planner 暴露没有注册执行器的 `python_function` 工具；`PolicyGuard` 也必须在执行前拒绝这类配置不完整的工具，避免“配置已更新但运行进程未加载代码”导致通用工具执行失败。
16. `small_talk_chat` 和 `introduce_robot_skills` 虽然是 L0 低风险工具，也必须满足 tool enabled、用户 allowed_tools、群 enabled、参数清洗和审计要求；可通过 `users."*"` 授权默认用户使用，但不能绕过显式禁用群或工具禁用配置。
17. `introduce_robot_skills` 的可介绍范围必须等于当前请求上下文中可暴露给 Planner 的 `available_tools` 再过滤 `small_talk_chat` 后的集合，因此不同用户、群、禁用工具或策略过滤后的介绍内容可以不同，但闲聊工具始终不应被介绍给用户。
