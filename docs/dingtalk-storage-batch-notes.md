# M2 钉钉与存储批次说明

本文面向 M2 钉钉与配置批次的实现、验收和交接，汇总 `docs/plan/01-dingtalk-integration.md`、`docs/plan/05-configuration-files.md`、`docs/plan/08-storage-and-api-routes.md` 中的关键要求。原始需求以 `docs/plan/` 为准，本文只做执行提示和检查清单，不替代原文。

## 批次范围

M2 对应计划索引中的“钉钉与配置批次”，主要覆盖钉钉 HTTP 回调、配置文件、SQLite 存储和 API 路由：

- 实现 `POST /dingtalk/callback` 的回调入口、签名校验、消息解析、`msgId` 去重、会话更新和群聊 @ 过滤。
- 实现最小钉钉机器人交互 demo 探针 `GET /robot`、回调入口 `POST /robot/chat`，以及当前代理剥离 `/robot` 前缀时的兼容入口 `POST /chat`；回调入口复用解析、会话、去重、策略和 Agent 编排边界。
- 接入 `sessionWebhook` 快速回复、私聊发送、主动群发、accessToken 缓存和文件发送封装。
- 补齐 `.env.example`、`config/groups.yaml`、`config/policy.yaml`、`config/tools.yaml` 中与钉钉、策略、工具和调试相关的配置约束。
- 建立默认 SQLite 存储表：`messages`、`sessions`、`tasks`、`audit_logs`。
- 提供 `/health`、`/ready` 和受保护的调试接口：`/debug/plan`、`/debug/langgraph`、`/debug/run-tool`。

## 验收条目

- 钉钉回调请求头必须读取 `timestamp` 和 `sign`；开启验签时使用 `timestamp + "\n" + app_secret` 计算 HMAC-SHA256 Base64，并用 `hmac.compare_digest` 比较。
- `timestamp` 与当前系统时间差超过 1 小时必须拒绝；生产环境不得关闭签名校验。
- 回调体至少解析 `msgId`、`conversationId`、`conversationType`、`conversationTitle`、`senderStaffId`、`senderNick`、`isInAtList`、`sessionWebhook`、`sessionWebhookExpiredTime`、`msgtype`、`text.content`。
- 重复 `msgId` 直接返回 200，不重复执行 LLM、工具或钉钉动作。
- 群聊只处理 `conversationType == "2"`、`isInAtList == true`、`msgtype == "text"` 的消息；非 @ 群消息记录后直接返回 200。
- 机器人单聊文本消息可以直接进入 Agent；群聊文本必须 @ 机器人后才进入 Agent。
- 群聊首版不支持文件、语音、视频等非文本消息，应通过 `sessionWebhook` 回复固定提示，引导用户私聊机器人上传文件。
- 文本内容为空时应回复“请提供指令内容”。
- 普通文本消息必须进入 `AgentOrchestrator.invoke`；确认或取消指令可以交由 `ConfirmationManager` 或清晰的 confirmation 节点处理。
- 所有异常对钉钉返回 200，同时记录错误并尽量通过 `sessionWebhook` 给出友好反馈，避免钉钉重试风暴。
- 启动时自动执行 SQLAlchemy `create_all`，默认 SQLite，后续保留迁移空间。
- `/ready` 可以在 dev 环境对缺失 DingTalk 配置返回 warning，但不得泄露 secret。

## 接口契约

### 公开接口

- `GET /health` 返回服务基础状态，包含 `ok`、`service`、`version`、`port`、`agent_framework`。
- `GET /ready` 检查数据库、LangGraph、Ollama 和关键配置完整性，返回详细但脱敏的 JSON。
- `POST /dingtalk/callback` 是钉钉 HTTP 回调入口，入口层负责验签、解析、去重、保存消息、更新会话、过滤消息和调用编排层。

### 调试接口

- 调试接口仅在 dev 且 `SECURITY_ALLOW_DEBUG_ROUTES=true` 时启用，并必须校验 `X-Debug-Token`。
- `POST /debug/plan` 只能生成 LLM plan 和 policy decision，不能执行真实工具。
- `POST /debug/langgraph` 需要构造 `DingTalkIncomingMessage`，调用 `AgentOrchestrator.invoke`，并返回可安全序列化的 `AgentState`。
- `POST /debug/run-tool` 用于本地工具调试，但仍必须经过 `PolicyGuard`。

### 最小机器人 demo 接口

- `GET /robot` 用于确认代理前缀能访问到服务，返回 `receive_path=/robot/chat`。
- `POST /robot/chat` 用于钉钉机器人 demo 回调入口，行为必须与正式回调入口保持同一安全边界。
- `POST /chat` 用于兼容当前 nginx/frp 剥离 `/robot` 前缀的转发形态；外部钉钉后台仍填写 `/robot/chat`。
- 回调入口都不能绕过 `PolicyGuard`、`ToolRegistry`、`AgentOrchestrator` 或 `DingTalkActionExecutor`。
- dry-run 模式下只返回可审计摘要；live 模式必须从配置读取 appKey、appSecret、robotCode 装配 `DingTalkSender`。

### 钉钉发送契约

- 当前会话回复优先使用 `sessionWebhook`，并关注 `sessionWebhookExpiredTime`。
- `DINGTALK_ACTION_DRY_RUN=true` 时，所有发送动作必须 dry-run，不访问钉钉公网 API；关闭 dry-run 后才进入 live 发送。
- live 模式下 `DingTalkSender` 必须使用配置中的 appKey、appSecret、robotCode 和缓存后的 accessToken 发送，不能硬编码任何密钥或 ID。
- 私聊发送使用 `POST https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend`，通过 `x-acs-dingtalk-access-token` 传入缓存后的 accessToken。
- 主动群发使用 `POST https://api.dingtalk.com/v1.0/robot/groupMessages/send`，必须使用 `openConversationId`，不得硬假设回调中的 `conversationId` 等同于 `openConversationId`。
- 第一版通过 `config/groups.yaml` 维护 `conversationId -> openConversationId` 映射；映射缺失时降级为 `sessionWebhook` 回复或返回清晰错误。
- 群内即时回复优先走 `SESSION_REPLY` + `sessionWebhook`；只有明确主动群发且存在映射时才走 `GROUP_PUSH`。
- 文件消息使用 `sampleFile`，`msgParam` 包含 `mediaId`、`fileName`、`fileType`；文件类型必须通过项目 allowlist 校验，demo 默认图片文件也必须走同一校验。
- 媒体上传应封装在 `DingTalkMediaClient` 中，并通过单元测试 mock 验证，不在业务流程中散落 HTTP 调用。
- 企业内部应用机器人发送文件前，媒体上传接口使用 `POST https://oapi.dingtalk.com/media/upload`；不要使用 `https://api.dingtalk.com/v1.0/robot/media/upload`。
- 媒体上传请求通过 query 携带 `access_token`，multipart/form-data 字段包含 `type=file` 和 `media=<本地文件>`；成功返回 `media_id` 或 `mediaId` 后，再通过 `groupMessages/send` 的 `sampleFile` payload 发送。
- 媒体上传或群文件发送失败时，应解析钉钉业务错误并记录脱敏摘要；如果当前回调仍有可用 `sessionWebhook`，优先发送失败反馈，避免用户在真实群聊里只看到无回复。

## 存储契约

- `messages` 保存钉钉入站消息，`msg_id` 必须唯一，用于回调去重。
- `sessions` 保存会话上下文，`session_webhook_redacted` 用于日志与审计展示，`session_webhook_encrypted_or_raw_dev` 仅允许开发环境原值或生产预留加密。
- `tasks` 保存一次处理任务的状态、意图、工具、风险等级、确认需求、结果和错误。
- `audit_logs` 保存策略判断、工具调用、钉钉动作等审计事件，输入输出只记录摘要，不保存敏感完整内容。

## 安全注意事项

- LLM 只能输出结构化 Plan，不能直接执行工具、Windows 命令、HTTP 请求或钉钉动作。
- `/debug/run-tool` 即使在开发环境也不能绕过 `PolicyGuard`。
- 日志和响应不得暴露 `accessToken`、`appSecret`、完整 `sessionWebhook`、调试 token 或文件内容。
- accessToken 必须缓存并在过期前按 `DINGTALK_ACCESS_TOKEN_REFRESH_SKEW_SECONDS` 刷新，禁止每次发送都重新获取。
- 高风险工具、重启服务、修改配置、发送敏感信息、群发消息和文件发送必须进入二次确认或拒绝流程。
- 文件发送只允许工作目录下的安全文件，并在发送前完成路径校验、类型白名单校验和媒体上传封装。
- Windows 命令工具只能来自白名单模板，使用参数化占位符、参数 schema、危险字符拦截、超时和 `shell=False`。

## 验证命令

M2 完成后建议至少记录以下实际命令结果；不可把未执行项写成已通过：

```powershell
.\.venv\Scripts\python.exe scripts/init_db.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe scripts/sample_dingtalk_callback.py
```

服务启动后建议验证：

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --host 0.0.0.0 --port 16498
Invoke-RestMethod http://127.0.0.1:16498/health
Invoke-RestMethod http://127.0.0.1:16498/ready
```

如果 M2 改动触及 LLM 或 LangGraph 编排入口，还需要补充：

```powershell
.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py
```

工具和策略相关验证至少应覆盖一个允许场景、一个拒绝场景和一个需要确认场景。钉钉发送、媒体上传和 accessToken 刷新应使用 mock，不在单元测试中真实调用钉钉公网 API。

最小机器人交互 demo 还应验证：`/robot/chat` 与代理剥前缀后的 `/chat` 能进入同一回调流程；私聊文本进入 Agent，群聊未 @ 不进入 Agent，群聊 @ 进入 Agent；`test_private_reply` 产生私聊回复动作，`test_group_reply` 产生当前群聊 `SESSION_REPLY`，且 dry-run 下不调用钉钉公网 API。

## 剩余风险

- 真实钉钉企业内部应用配置、机器人编码、回调签名和群会话映射依赖用户环境，文档与测试只能提供样例和 mock 验证。
- live 模式需要用户在本地 `.env` 中填入真实 appKey、appSecret、robotCode；文档、测试和示例不得包含真实值。
- 主动群发依赖 `openConversationId` 映射完整性；映射缺失时必须有明确降级策略。
- 媒体上传接口参数若仍存在平台细节不确定性，应保持封装隔离并标注 TODO，避免阻塞普通文本回调能力。
- `sessionWebhook` 的生产加密或最小化存储方案仍需后续安全评估。
- 第一版同步处理回调可能在长任务场景下接近钉钉超时边界，代码结构需保留后续切换后台任务的空间。
- `/ready` 中的 Ollama 轻量检查可能受本地模型服务启动状态影响；验收记录需要区分配置缺失、服务不可达和模型未拉取。

## 2026-06-08 文档同步记录

本文由 M2 文档同步 worker 根据三份计划文档新增，未修改 `docs/plan/` 原文。后续主 Agent 完成 M2 实现和验证后，可在本节追加实际修改文件、验证命令输出和未完成项。

## 2026-06-09 文档同步记录

本文补充最小钉钉机器人交互 demo 的文档要求：`GET /robot`、`POST /robot/chat`、代理剥前缀兼容 `POST /chat`、私聊或群聊 @ 进入 Agent、`DINGTALK_ACTION_DRY_RUN`、live 模式 `DingTalkSender` 装配、`test_private_reply` / `test_group_reply` 回复动作，以及群内即时回复优先 `sessionWebhook`、不把 `conversationId` 当 `openConversationId` 的约束。未写入真实密钥、真实用户 ID 或真实群 ID。
