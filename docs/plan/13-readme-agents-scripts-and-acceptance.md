README.md 必须包含：
1. 项目简介。
2. 架构图，使用文本图即可。
3. LangGraph 工作流图，至少展示：
   receive -> plan -> policy -> confirmation -> execute -> summarize -> action -> audit
4. Windows 本地启动步骤：
   py -3.10 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   copy .env.example .env
   python scripts/init_db.py
   uvicorn app.main:app --host 0.0.0.0 --port 16498
5. Ollama 检查：
   ollama list
   ollama run deepseek-r1:14b
   python scripts/smoke_test_ollama.py
6. LangGraph 检查：
   python scripts/smoke_test_langgraph.py
7. 钉钉开发者后台配置：
   - 企业内部应用机器人
   - HTTP 回调地址：
     https://你的域名/dingtalk/callback
   - 如果本机测试，可使用内网穿透，但生产要用 HTTPS
8. 环境变量说明。
   - `DINGTALK_ACTION_DRY_RUN=true` 时钉钉动作只输出 dry-run 摘要，不访问公网 API
   - `DINGTALK_ACTION_DRY_RUN=false` 的 live 模式必须配置 appKey、appSecret、robotCode，并继续避免在日志和文档中暴露真实值
9. 安全说明：
   - LLM 不直接执行工具
   - LangGraph 只编排状态流
   - Windows 命令白名单
   - PolicyGuard
   - 高风险操作二次确认
   - 日志脱敏
10. 如何新增工具。
11. 如何新增 LangGraph 节点。
12. 如何新增钉钉动作。
13. 最小机器人交互 demo：
    - `GET /robot`、`POST /robot/chat` 和代理剥前缀兼容 `POST /chat`
    - 群聊 @ 机器人或机器人单聊进入 Agent
    - `test_private_reply` 演示工具结果私聊回复
    - `test_group_reply` 演示工具结果回到当前群会话，优先使用 sessionWebhook
14. 已知限制：
    - 第一版只实现 HTTP 回调，不实现 Stream
    - 第一版群聊只处理文本
    - 主动群发需要配置 conversationId -> openConversationId 映射
    - 媒体上传参数可能需要根据实际钉钉文档/联调调整
    - human-in-the-loop 第一版用 pending task + 文本确认，后续可换 LangGraph interrupt
15. 测试命令：
    pytest
    ruff check .
16. 生产部署建议：
    - 使用低权限 Windows 用户运行
    - 不要用管理员权限运行服务
    - 不要把 .env 提交到 Git
    - 使用反向代理提供 HTTPS
    - 限制 16498 端口访问来源
    - 日志轮转

AGENTS.md 必须包含给后续 Codex/AI 编码助手的项目规则：
1. 不得绕过 PolicyGuard。
2. 不得让 LLM 原始输出直接进入 shell。
3. 不得在业务节点里散落钉钉 HTTP 请求。
4. LangGraph graph.py 只定义节点和边，具体业务在 nodes.py 或 service 类。
5. 所有新工具必须写 schema、risk_level、测试。
6. 所有新节点必须有单元测试。
7. 所有外部 API 调用必须 mock 测试。
8. 不得泄露 secret。

run_dev.ps1 内容要求：
1. 自动进入项目目录。
2. 激活 .venv。
3. 启动：
   uvicorn app.main:app --host 0.0.0.0 --port 16498 --reload

run_dev.bat 同理。

脚本要求：

1. scripts/init_db.py
   - 初始化 SQLite
   - 创建 data/、workspace/、logs/
   - 打印完成状态

2. scripts/smoke_test_ollama.py
   - 请求 OLLAMA_BASE_URL /api/tags
   - 如果 Ollama 不可用，打印 warning 并 exit code 0，避免 CI 阻塞
   - 如果可用，尝试一次轻量 chat，并验证能拿到响应

3. scripts/smoke_test_langgraph.py
   - 不依赖真实 Ollama
   - 使用 mock LLMPlanner
   - 构造消息“查一下系统状态”
   - 调用 AgentOrchestrator.invoke
   - 验证经过 LangGraph，输出 final state
   - 必须 exit code 0

4. scripts/sample_dingtalk_callback.py
   - 向本地 http://127.0.0.1:16498/dingtalk/callback 发送模拟钉钉回调
   - dev 模式下允许关闭签名或自动生成正确签名
   - 打印 HTTP 状态和返回体
   - 使用 dry-run sessionWebhook，不能访问真实钉钉

实现细节优先级：
第一阶段必须完成并可运行：
1. FastAPI 服务。
2. 配置加载。
3. SQLite 初始化。
4. 钉钉回调验签。
5. 钉钉消息解析。
6. msgId 去重。
7. Ollama LLMClient structured plan。
8. LangGraph AgentState、nodes、graph、orchestrator。
9. PolicyGuard。
10. ToolRegistry。
11. ToolDefinition 支持 response_target / response_format，用于控制工具执行后的默认回复目标和格式。
12. system_status 工具。
13. windows_service_status 工具。
14. generate_text_report 工具。
15. sessionWebhook 回复。
16. `test_private_reply` 和 `test_group_reply` demo 工具。
17. 私聊文本发送接口封装。
18. 文件发送接口封装，媒体上传可 mock-friendly。
19. 单元测试。
20. README。
21. PLAN.md 和 PROGRESS.md。

第二阶段只需要预留，不要实现：
1. PydanticAI adapter。
2. Stream receive mode。
3. 复杂异步队列。
4. 真正 LangGraph interrupt human-in-the-loop。
5. 卡片交互。
6. Web 管理后台。

编码风格要求：
1. 类型注解尽量完整。
2. 函数要短，职责单一。
3. 不要写一个巨大的 main.py。
4. HTTP 调用统一使用 httpx。
5. Pydantic schema 放在 schemas.py，不要散落。
6. 路由层不要写业务逻辑，只调用 receiver/orchestrator。
7. LangGraph 节点函数要小而可测。
8. 任何 TODO 都要写明原因和后续动作。
9. 不要吞异常。
10. 测试中不要真的调用钉钉公网 API。
11. 测试中不要真的执行危险 Windows 命令。
12. 默认配置必须安全：restart_windows_service disabled。

验收标准：
1. 新建虚拟环境后 pip install -r requirements.txt 成功。
2. python scripts/init_db.py 成功。
3. python scripts/smoke_test_langgraph.py 成功。
4. 如果 Ollama 正在运行，python scripts/smoke_test_ollama.py 能完成一次轻量请求；如果 Ollama 不可用，脚本必须给出 warning 而不是崩溃。
5. pytest 通过。
6. ruff check . 通过；如果存在格式问题，自动修复。
7. uvicorn app.main:app --host 0.0.0.0 --port 16498 成功启动。
8. GET http://127.0.0.1:16498/health 返回 ok，且 agent_framework=langgraph。
9. GET http://127.0.0.1:16498/ready 返回数据库状态、LangGraph 状态、Ollama 状态、配置状态。
10. 使用 scripts/sample_dingtalk_callback.py 可以模拟一条 @ 机器人文本消息，进入 LangGraph workflow，并在没有真实 sessionWebhook 时输出 dry-run 日志。
11. 使用 `GET /robot`、`POST /robot/chat` 或代理剥前缀后的 `POST /chat` 可以验证最小机器人交互 demo：私聊消息进入 Agent，群聊未 @ 不进入 Agent，群聊 @ 后进入 Agent。
12. `test_private_reply` 工具执行后生成 `PRIVATE_REPLY`；`test_group_reply` 工具执行后生成当前群聊 `SESSION_REPLY`，并优先使用 sessionWebhook。
13. LLM 输出非法 JSON 时不会执行任何工具。
14. LLM 请求重启服务时，如果工具 disabled 或风险高，必须被 PolicyGuard 拦截或要求确认。
15. 任何代码路径都不能让用户自然语言直接变成 shell 命令执行。
16. 最终 PROGRESS.md 必须记录所有验收命令和结果。

请按照以下执行方式工作：
1. 先阅读本提示词并创建 PLAN.md。
2. 然后更新 AGENTS.md，把项目安全规则写进去。
3. 再直接创建项目文件。
4. 每完成一个主要模块就运行相关测试或静态检查。
5. 如果 LangGraph SQLite checkpoint 依赖或 API 在当前环境中有问题，不要卡住项目；先使用 MemorySaver 跑通，保留 checkpointer abstraction 和 TODO。
6. 如果钉钉媒体上传接口细节不确定，不要卡住整个项目；封装 adapter，写 TODO，mock 测试先通过。
7. 不要向我追问基础配置值，缺失值全部使用 .env.example 占位。
8. 最终输出：
   - 创建了哪些文件
   - LangGraph workflow 如何运行
   - 如何启动
   - 如何测试
   - 哪些地方需要我填真实钉钉配置
   - 哪些地方需要我联调钉钉媒体上传
   - 所有验收命令的结果
   - 已知 TODO
