从空仓库开始，实现并跑通一个 Windows + Python 3.10 的钉钉本地 LLM Agent 机器人后台项目。项目必须使用 Ollama 作为本地 LLM 服务，第一版就必须引入 LangGraph 作为 Agent 工作流编排框架。服务固定部署端口为 16498。停止条件：项目文件创建完成、依赖安装成功、数据库初始化成功、pytest 全部通过、ruff check 通过、uvicorn 能在 16498 端口启动、/health 可访问、/ready 可返回状态、scripts/sample_dingtalk_callback.py 能模拟钉钉 @ 机器人消息并完整走通 LangGraph 工作流，且不会让 LLM 直接执行任何工具或 Windows 命令。

你现在是一个资深 Python 后端工程师 + LangGraph Agent 架构师 + 企业 IM 机器人架构师 + Windows 安全工程师。请在当前空仓库中，从 0 开始搭建一个可运行的 Python 3.10 项目。

项目名称：dingtalk-local-llm-agent-bot

核心目标：
构建一个部署在 Windows 服务器上的钉钉企业内部应用机器人后台服务。服务运行端口固定为 16498。用户在钉钉群聊中 @ 机器人，或者在人与机器人单聊中发送消息后，本服务接收钉钉消息，调用本地 Ollama 模型 deepseek-r1:14b / deepseek-r1:32b 做意图分析，生成结构化 Plan。Agent 工作流第一版必须使用 LangGraph StateGraph 实现。服务端不能让 LLM 直接执行工具，必须经过独立 PolicyGuard 校验后，再调用白名单工具、Windows 命令、本地 HTTP 服务或钉钉动作执行器。机器人最终可以群内回复、私聊用户、发送文本、发送 Markdown、发送文件。

请严格遵守以下架构约束：
1. 本地 LLM 框架：Ollama。
2. Agent 工作流框架：第一版必须使用 LangGraph，不要留到第二版。
3. LangGraph 使用方式：必须使用 StateGraph 自定义节点，不要使用 LangChain create_agent 或 LangChain 预置 Agent 自动执行工具。
4. 模型接口：统一封装成 LLMClient，外部业务代码不得直接调用 Ollama。
5. 工具调用：LLM 只负责 plan，不直接 execute。
6. 安全层：PolicyGuard 必须独立存在，工具执行前必须经过 PolicyGuard。
7. Windows 命令：只允许白名单模板，严禁执行 LLM 原始生成命令。
8. 钉钉动作：独立 DingTalkActionExecutor / DingTalkSender，不要散落在业务逻辑里。
9. 项目必须可在 Windows + Python 3.10 下运行。
10. 服务端口固定默认 16498，但要允许通过 .env 覆盖。
11. 所有敏感配置必须来自 .env 或环境变量，不允许硬编码 AppSecret、accessToken、sessionWebhook、API Key。
12. 第一版以 HTTP 回调模式为主，不实现钉钉 Stream 模式；但保留 receive_mode 配置项和 Stream TODO/stub。
13. 第一版必须让 Codex 实际跑通，不允许只生成代码不验证。
14. 每完成一个里程碑，必须运行对应测试或 smoke test。
15. 如果发现依赖版本 API 有变化，必须主动修复代码适配，直到验收命令通过。

重要事实与技术依据：
1. LangGraph 是低层级 orchestration runtime，适合构建长运行、有状态 Agent。第一版必须利用它来表达工作流节点和状态流转。
2. LangGraph 不应被用成黑盒自动 Agent。本项目必须保持显式节点：
   - parse_message
   - plan_with_llm
   - evaluate_policy
   - handle_confirmation
   - execute_tool
   - summarize_result
   - decide_actions
   - send_actions
   - persist_audit
3. LangGraph 支持 persistence/checkpoint 概念。第一版至少要实现 MemorySaver 或 SQLite checkpointer 的封装；如果 SQLite checkpointer 依赖安装顺利，优先使用 langgraph-checkpoint-sqlite；如果 Windows 兼容或依赖问题导致阻塞，先用 MemorySaver 跑通，并在 README/TODO 中写清楚如何切换到 SQLite checkpoint。
4. LangGraph workflow 必须通过 thread_id 关联一次对话。thread_id 建议：
   - 群聊：conversationId:senderStaffId
   - 单聊：senderStaffId
   - 如果缺少 senderStaffId，使用 conversationId:anonymous
5. LangGraph 的 human-in-the-loop 思路要通过 ConfirmationManager 和 DB pending task 实现，不要第一版直接上复杂中断机制。可在代码中预留 LangGraph interrupt/TODO。

