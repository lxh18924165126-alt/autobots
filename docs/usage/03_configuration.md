# 配置说明

## 配置来源

- `.env`：运行环境变量，来源模板是 `.env.example`。
- `app/core/config.py`：Pydantic Settings 默认值和字段定义。
- `config/tools.yaml`：工具注册、风险等级、启用状态、响应目标和参数 schema。
- `config/policy.yaml`：用户权限、群权限和风险等级策略。
- `config/groups.yaml`：群启用状态、`open_conversation_id` 映射和群工具权限。

代码默认值和 `.env.example` 可能不完全一致。部署时以当前 `.env` 为准；排查差异时以 `app/core/config.py` 中字段定义作为代码事实来源。

## 基础服务配置

- `APP_ENV`：环境名。
- `HOST`：监听地址。
- `PORT`：服务端口。`run_service.ps1` 和 Windows Service 安装会读取；`run_dev.ps1` 当前固定 16498。
- `DATABASE_URL`：SQLite URL，MVP 只支持 `sqlite:///...`。
- `LOG_LEVEL`：日志级别。

## 钉钉配置

- `DINGTALK_APP_KEY`、`DINGTALK_APP_SECRET`、`DINGTALK_ROBOT_CODE`：企业内部应用机器人凭据。
- `DINGTALK_VERIFY_CALLBACK_SIGNATURE`：是否校验回调签名。生产环境应保持开启。
- `DINGTALK_ACTION_DRY_RUN`：是否 dry-run 钉钉发送动作。真实发送前必须显式设为 `false`。
- `DINGTALK_CORP_ID`、`DINGTALK_TODO_AUTH_SCOPES`、`DINGTALK_OPEN_AUTH_SDK_URL`：待办和授权相关配置。

## LLM 与 LangGraph

- `OLLAMA_BASE_URL`：Ollama 地址。
- `OLLAMA_MODEL`：Planner 使用模型。
- `OLLAMA_FALLBACK_MODEL`：备用模型。
- `OLLAMA_CHAT_MODEL`：闲聊、技能介绍和 git 摘要等轻量回复模型。
- `LANGGRAPH_CHECKPOINT_MODE`：`memory` 或 SQLite checkpoint 模式。
- `LANGGRAPH_SQLITE_CHECKPOINT_PATH`：SQLite checkpoint 路径。
- `LANGGRAPH_DEFAULT_THREAD_PREFIX`：默认 thread 前缀。

## 记忆配置

- 短期记忆使用 SQLite，按 `conversation_id + sender_staff_id` 隔离当前会话上下文。
- 长期语义记忆使用本地 OSS mem0，`MEMORY_LONG_TERM_PROVIDER=none` 时默认关闭；启用前应确认 mem0 的 embedding、向量库和索引存储均为本地可控资源。
- 主要配置项包括 `MEMORY_ENABLED`、`MEMORY_SHORT_TERM_ENABLED`、`MEMORY_LONG_TERM_PROVIDER`、`MEMORY_MAX_CONTEXT_TURNS`、`MEMORY_TOP_K` 和 `MEMORY_MEM0_*`；`agent_id` 固定为 `dingtalk-local-llm-agent-bot`。
- `MEMORY_MEM0_VECTOR_STORE_PROVIDER/HOST/PORT/COLLECTION` 控制本地向量库连接；`MEMORY_MEM0_LLM_MODEL`、`MEMORY_MEM0_EMBEDDER_MODEL` 和 `MEMORY_MEM0_EMBEDDING_MODEL_DIMS` 控制本地模型与向量维度。
- 群聊长期记忆作用域为 `user_id=dingtalk:g:{conversation_id}:u:{sender_staff_id}`；私聊作用域为 `user_id=dingtalk:private:u:{sender_staff_id}`。
- 长期记忆写入使用 `run_id=thread_id`，便于追踪当前 LangGraph 会话线程。
- 用户发送“忘掉当前会话我的记忆”时，只清理当前会话中当前用户的短期记忆和同一作用域的长期记忆。
- 敏感内容、高风险工具结果、`PolicyGuard` 拒绝和安全拒绝内容不得写入长期记忆。

## 安全与权限

- `SECURITY_REQUIRE_GROUP_WHITELIST`：是否要求群在 `config/groups.yaml` 中登记。
- `SECURITY_ALLOW_DEBUG_ROUTES`：是否启用 `/debug/*`。
- `DEBUG_TOKEN`：调试接口请求头 `X-Debug-Token`。
- `CONTACTS_API_ENABLED`、`CONTACTS_API_TOKEN`：联系人接口开关和 Bearer token。
- `PMGO_NOTIFY_TOKEN`：PMGO 调用机器人任务分配通知接口的 Bearer token。
- `SECURITY_DEFAULT_MAX_TOOL_TIMEOUT_SECONDS`：默认工具超时。

## 外部系统集成

- 激活码集成使用 `ACTIVATION_BACKEND_*`、`ACTIVATION_CALLBACK_*`、`ACTIVATION_APPROVAL_*`、`ACTIVATION_DEFAULT_VALID_DAYS`、`ACTIVATION_HMAC_TIME_WINDOW_SECONDS`。
- PMGO 集成使用 `PMGO_BACKEND_*`、`PMGO_TASK_ADMIN_*`、`PMGO_TASK_UNKNOWN_PROJECT_ID`、`PMGO_TASK_PROJECT_CONFIDENCE_THRESHOLD`、`PMGO_TASK_PENDING_TTL_SECONDS`、`PMGO_BATCH_TASK_MAX_ITEMS`、`PMGO_BATCH_TASK_MAX_TEXT_CHARS`、`PMGO_NOTIFY_TOKEN`。
- `PMGO_BATCH_TASK_MAX_ITEMS`：单次批量拆分、预览和创建的任务上限，默认 `30`；超过上限时机器人会要求用户分批提交。
- `PMGO_BATCH_TASK_MAX_TEXT_CHARS`：单次批量需求原文最大长度，默认 `12000`；超过上限时机器人不会进入拆分和确认流程。
- `create_pmgo_task_batch` 批量建单工具会先发送预览和确认指令，确认后才调用 PMGO 创建接口；项目低置信时复用 `PMGO_TASK_PROJECT_CONFIDENCE_THRESHOLD` 和 `PMGO_TASK_PENDING_TTL_SECONDS` 的追问规则。
- 安装包构建使用 `INSTALLER_BUILD_*` 和 `PARAMETERIZED_PLATFORM_BUILD_*`。

## 不能提交到 Git 的内容

- `.env`
- `config/git_credentials.local.ini`
- `data/`
- `logs/`
- `workspace/`
- `/downloads/`
- `.venv/`、`venv/`
- 真实 AppKey、AppSecret、RobotCode、accessToken、sessionWebhook、HMAC secret、数据库文件、日志和安装包产物。

## 差异说明

- README 和 `.env.example` 推荐模型可能与 `app/core/config.py` 默认模型不同。
- README 中公网回调端口可能是反向代理端口，服务默认本地端口是 `16498`。
- `docs/plan/` 是历史需求拆分，不等于当前实现状态。
