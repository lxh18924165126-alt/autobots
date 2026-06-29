# 数据模型与配置

## 数据库

MVP 仅支持 SQLite。默认 `DATABASE_URL` 为 `sqlite:///./data/bot.db`，数据库初始化由 `scripts/init_db.py` 或服务启动链路触发，内部使用 `Base.metadata.create_all()`。

未发现 Alembic、migration 目录或 schema version 表。

## 表实体

| 表 | ORM 类 | 用途 |
| --- | --- | --- |
| `messages` | `Message` | 钉钉消息记录和 `msg_id` 去重 |
| `sessions` | `SessionRecord` | 会话、发送人、sessionWebhook 脱敏值和开发态原值/加密占位 |
| `memory_turns` | `MemoryTurn` | SQLite 短期记忆轮次，按 `conversation_id + sender_staff_id` 读取和删除 |
| `tasks` | `Task` | Agent 任务、确认任务、工具参数、结果和错误 |
| `audit_logs` | `AuditLog` | 审计日志表，当前写入链路待确认 |
| `download_files` | `DownloadFile` | 安装包下载记录和下载次数 |
| `dingtalk_user_authorizations` | `DingTalkUserAuthorization` | 钉钉用户授权 token |
| `dingtalk_auth_states` | `DingTalkAuthState` | 授权 state 生命周期 |
| `activation_code_requests` | `ActivationCodeRequest` | 激活码申请审批记录 |
| `activation_callback_nonces` | `ActivationCallbackNonce` | HMAC nonce 防重放 |
| `pmgo_task_requests` | `PmgoTaskRequest` | PMGO 建单和项目追问状态 |
| `pmgo_task_batches` | `PmgoTaskBatch` | PMGO 批量建单草稿、拆分结果、确认任务号和创建结果 |

## 记忆数据

群聊/用户分区记忆包含两类数据：

- SQLite 短期记忆：保存当前会话内的轻量上下文，必须按 `conversation_id + sender_staff_id` 隔离。群聊中同一 `conversation_id` 下不同 `sender_staff_id` 不共享短期记忆，私聊也不与群聊共享。
- 本地 OSS mem0 长期语义记忆：用于长期偏好、稳定事实和可复用背景，默认关闭。启用后必须使用本地 mem0 后端，调用时固定 `agent_id=dingtalk-local-llm-agent-bot`，并使用 `run_id=thread_id`。

长期记忆作用域 ID：

- 群聊：`user_id=dingtalk:g:{conversation_id}:u:{sender_staff_id}`。
- 私聊：`user_id=dingtalk:private:u:{sender_staff_id}`。

用户要求忘掉当前会话记忆时，只删除当前会话当前用户的 SQLite 短期记忆和同一作用域的 mem0 记忆。敏感内容、高风险工具结果、策略拒绝和安全拒绝不得写入长期记忆。

## 文件存储

- `data/`：SQLite 和 Windows Service 运行文件。
- `logs/`：服务日志。
- `workspace/`：工具工作目录。
- 安装包下载登记指向配置的 Output 目录，不复制到 `workspace`。
- LangGraph SQLite checkpoint 默认 `./data/langgraph_checkpoints.sqlite`。

## 配置项

配置来源：

- `app/core/config.py::Settings`
- `.env`
- `config/tools.yaml`
- `config/policy.yaml`
- `config/groups.yaml`

配置大类：

- 基础服务：`APP_ENV`、`HOST`、`PORT`、`DATABASE_URL`、`LOG_LEVEL`
- 钉钉：`DINGTALK_*`
- Ollama：`OLLAMA_*`
- LangGraph：`LANGGRAPH_*`
- 记忆：`MEMORY_ENABLED`、`MEMORY_SHORT_TERM_ENABLED`、`MEMORY_LONG_TERM_PROVIDER`、`MEMORY_MAX_CONTEXT_TURNS`、`MEMORY_TOP_K` 和 `MEMORY_MEM0_*`；长期记忆通过 `MEMORY_LONG_TERM_PROVIDER=none` 默认关闭，开启时需配置本地 OSS mem0 后端，`agent_id` 固定为 `dingtalk-local-llm-agent-bot`
- 安全：`SECURITY_*`、`DEBUG_TOKEN`
- 联系人：`CONTACTS_API_*`
- 激活码：`ACTIVATION_*`
- PMGO：`PMGO_*`，其中批量建单限制由 `PMGO_BATCH_TASK_MAX_ITEMS` 和 `PMGO_BATCH_TASK_MAX_TEXT_CHARS` 控制
- 安装包构建：`INSTALLER_BUILD_*`、`PARAMETERIZED_PLATFORM_BUILD_*`

PMGO 批量建单数据要点：

- `pmgo_task_batches.batch_no` 是批次号，确认任务通过 `tool_args_json={"mode": "create", "batch_no": ...}` 恢复执行。
- `split_items_json` 保存拆分后的标题和描述，`confirmation_task_no` 保存用户需要回复的确认任务号。
- `status` 包含 `WAITING_PROJECT`、`WAITING_CONFIRMATION`、`CREATED`、`PARTIAL_FAILED` 等批量流程状态。
- `result_json` 保存逐条创建结果；重试确认时已成功项不会重复调用 PMGO 创建接口。

PMGO 单条建单数据要点：

- `pmgo_task_requests.message_attachments_json` 保存原始 richText 图片附件元数据，用于项目追问后继续上传图片附件。
- `pmgo_task_requests.project_candidates_json` 保存项目低置信追问时给用户展示的候选项目，用户回复序号后按该列表恢复项目 ID。

## 初始化和迁移

初始化：

```powershell
python scripts/init_db.py
```

迁移：未发现正式迁移机制。修改 ORM 模型前需要补充迁移策略或手工兼容方案。

## 备份恢复

未发现备份恢复脚本。当前可操作对象包括：

- `data/bot.db`
- `data/langgraph_checkpoints.sqlite`
- SQLite 短期记忆表或文件；mem0 本地向量/索引存储目录也应纳入同一备份策略
- 运行日志和安装包输出目录
- 定时构建状态文件 `data/installer-build-status.json`
- 定时构建独立运行日志目录 `logs/installer-builds/`

备份时应避免泄露 sessionWebhook、授权 token、HMAC secret、完整激活码等敏感内容。

## 安全配置

- `.env` 和 `config/git_credentials.local.ini` 不提交。
- `app/core/redaction.py` 对敏感 key 做递归脱敏。
- `contacts_api_token`、HMAC secret、debug token 等字段在 Settings 中 `repr=False`。
- 下载文件路径通过白名单 Output 目录校验。
