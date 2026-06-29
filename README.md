# 钉钉本地 LLM Agent 机器人

钉钉本地 LLM Agent 机器人是一个 Windows + Python 3.10 后端服务，用于接收钉钉企业内部应用机器人的 HTTP 回调，通过本地 Ollama 模型生成结构化 Plan，并在独立 PolicyGuard 校验后调用白名单工具、Windows 命令或钉钉动作执行器。

首版固定以 FastAPI、SQLite、Ollama 和 LangGraph StateGraph 为核心，默认端口为 `16498`，可通过 `.env` 覆盖。

## 架构图

```text
DingTalk HTTP Callback
        |
        v
FastAPI routes -> DingTalk receiver -> AgentOrchestrator
        |                                  |
        |                                  v
        |                         LangGraph StateGraph
        |                                  |
        v                                  v
SQLite audit/store <- PolicyGuard <- LLM structured Plan
        |                                  |
        v                                  v
DingTalkSender / ActionExecutor <- ToolRegistry / WindowsCommandExecutor
```

## LangGraph 工作流

```text
receive -> plan -> policy -> confirmation -> execute -> summarize -> action -> audit
```

首版使用显式 `StateGraph` 节点，不使用 LangChain `create_agent` 或自动工具执行器。LLM 只输出结构化 Plan，不能直接执行工具、Shell、HTTP 请求或钉钉动作。可进入 Agent 的普通消息应尽量归一为一个工具计划；普通闲聊、低置信度、澄清类或没有明确业务工具的意图归类为 `small_talk_chat` 闲聊工具，并继续经过 `ToolRegistry`、`PolicyGuard` 和审计；`reject` 等安全拒绝仍不执行工具。
群聊触发二次确认时，用户仍需 @ 机器人回复确认或取消；同一会话且当前用户只有一个未过期待确认任务时，可直接回复 `@机器人 确认` 或 `@机器人 取消`。如果存在多个待确认任务，仍需回复 `@机器人 确认 task-xxxx` 或 `@机器人 取消 task-xxxx`。确认命令会跳过 LLM，但会重新经过 `PolicyGuard` 后再恢复执行。

## 群聊/用户分区记忆

记忆分为 SQLite 短期记忆和本地 OSS mem0 长期语义记忆。短期记忆服务当前会话上下文，按 `conversation_id + sender_staff_id` 隔离；长期语义记忆默认关闭，启用后必须使用本地 mem0 后端，不接入公网记忆服务。

长期记忆作用域约定：

- 群聊：`user_id=dingtalk:g:{conversation_id}:u:{sender_staff_id}`
- 私聊：`user_id=dingtalk:private:u:{sender_staff_id}`
- `agent_id=dingtalk-local-llm-agent-bot`
- `run_id=thread_id`

用户可以在当前群聊或私聊中要求“忘掉当前会话我的记忆”，只清理当前会话中当前用户的记忆，不影响同一群内其他用户或该用户的其他会话。长期记忆写入采取保守策略：敏感内容、高风险工具结果、`PolicyGuard` 拒绝或安全拒绝内容不得写入长期记忆。

## Windows 本地启动

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python scripts/init_db.py
uvicorn app.main:app --host 0.0.0.0 --port 16498
```

也可以使用：

```powershell
.\run_dev.ps1
```

## Windows Service 部署

开发脚本 `run_dev.ps1` 带 `--reload`，只用于本地调试。生产或长期运行应安装为正式 Windows Service：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install
```

安装脚本必须在管理员 PowerShell 中运行。服务名称为 `DingTalkLocalLLMAgentBot`，默认自动启动，并配置失败后自动重启。常用命令：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 status
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 restart
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 stop
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 remove
```

代码或服务包装配置更新后，可用重打包重启脚本刷新并重启服务，脚本会检查服务状态和 `/health`：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -SkipDependencyInstall
```

正式执行前可追加 `-DryRun` 预览动作。完整参数见 `docs/windows-service-deployment.md`。

安装脚本使用 WinSW 将 `.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port <PORT>` 包装为 Windows Service。`PORT` 优先读取 `.env`，否则使用 `16498`。WinSW 运行文件和 XML 会生成到 `data/windows-service/`，服务日志写入 `logs/`。

手动诊断仍可运行不带 reload 的脚本：

```powershell
.\run_service.ps1
```

## Ollama 检查

```powershell
ollama list
ollama run qwen3:8b
python scripts/smoke_test_ollama.py
```

如果本机未启动 Ollama，smoke 脚本会输出 warning 并以 `0` 退出，避免阻塞基础测试。

## LangGraph 检查

```powershell
python scripts/smoke_test_langgraph.py
```

该脚本使用 mock planner 构造“查一下系统状态”消息，调用 `AgentOrchestrator.invoke()`，验证请求会经过 LangGraph workflow、PolicyGuard、工具执行、动作 dry-run 和审计事件。

## 回调模拟

本地联调时可临时关闭回调验签后运行模拟脚本：

```powershell
$env:DINGTALK_VERIFY_CALLBACK_SIGNATURE="false"
uvicorn app.main:app --host 127.0.0.1 --port 16498
python scripts/sample_dingtalk_callback.py
```

脚本会向 `http://127.0.0.1:16498/robot/chat` 发送一条群聊 @ 机器人文本消息，明确请求 `test_group_reply` 工具，并校验 LLM Plan、PolicyGuard、工具执行和群内 session 回复 dry-run。没有真实 `sessionWebhook` 或钉钉配置时，动作执行器保持 dry-run，不访问钉钉公网。

## 钉钉开发者后台配置

- 应用类型：企业内部应用机器人
- 回调模式：HTTP
- HTTP 回调地址：`http://14.22.85.30:6498/robot/chat`
- 本机联调可使用内网穿透，生产必须使用 HTTPS
- 当前服务同时提供应用内 `/robot/chat` 和 `/chat` 两个入口；公网仍填写 `/robot/chat`，`/chat` 仅用于兼容反向代理剥离 `/robot` 前缀的部署。
- `GET /robot/chat` 与 `GET /chat` 仅用于钉钉后台或代理连通性探针；真实钉钉消息必须通过 `POST` 进入。

真实 `AppKey`、`AppSecret`、`RobotCode`、回调 Token 和群会话映射只能写入 `.env` 或配置文件，不要提交到 Git。

需要填入真实值的位置：

- `.env`：`DINGTALK_APP_KEY`、`DINGTALK_APP_SECRET`、`DINGTALK_ROBOT_CODE`；真实发送时设置 `DINGTALK_ACTION_DRY_RUN=false`
- `config/groups.yaml`：真实 `conversationId`、`open_conversation_id`、允许工具列表
- `config/policy.yaml`：真实用户 ID、角色、允许工具列表

当前 demo 可以将 `.env` 中的 `SECURITY_REQUIRE_GROUP_WHITELIST=false` 用于免群白名单接入新群；`config/policy.yaml` 中的 `users."*"` 作为默认组织成员策略，当前配置为 `allowed_tools: ["*"]`，已配置且启用的群也默认允许全部工具。工具仍必须处于 enabled 状态，并继续经过群启用、参数校验、风险等级和二次确认。

最小交互 demo 内置以下低风险交互工具：

- `introduce_robot_skills`：技能介绍工具。当用户询问“你会什么”“有哪些工具/技能”“能做什么”时，工具基于当前可暴露给 Planner 的工具摘要，调用 `OLLAMA_CHAT_MODEL` 小模型生成简短能力介绍。介绍内容不暴露闲聊工具、命令模板、密钥、路径或 webhook。
- `small_talk_chat`：闲聊工具。当 Planner 判断消息只是问候、闲聊、表达情绪、低置信度、原本会 `ask_clarification`/`no_action`，或不需要其他明确业务工具时，输出或被编排层规范化为 `run_tool + small_talk_chat`，工具再调用 `OLLAMA_CHAT_MODEL` 指定的小模型生成自然回复。该工具仍经过 `ToolRegistry`、`PolicyGuard` 和审计，不绕过用户/群权限；安全拒绝 `reject` 不归入闲聊工具。
- `test_private_reply`：工具配置为 `response_target=private`，执行后通过钉钉 OpenAPI 主动私聊当前用户。
- `test_group_reply`：工具配置为 `response_target=group`，群聊 @ 机器人时通过当前 `sessionWebhook` 回复群内，不把普通 `conversationId` 当成 `openConversationId` 使用。
- `send_demo_group_file`：测试群聊文件发送工具，默认发送 `workspace/demo-files/6c6ee6a5a15ac0a5188b1b3e82c5d737.png`；文件必须位于 `WORKSPACE_DIR` 下，并且目标群需要在 `config/groups.yaml` 配置 `open_conversation_id`。
- `send_middleware_installer_package`：发送中间件平台安装包工具。工具从 `INSTALLER_BUILD_WORKING_DIR\Output` 选择最新安装包，以该安装包打包时间为锚点，汇总打包时间往前 7 天到打包时间之间的中间件仓库 git 日志，生成 Markdown 改动简介，并在本服务中创建安装包下载页链接发送到当前群。同一版本安装包会沿用同一个 URL；下载页展示安装包名称、打包时间、下载次数和下载按钮。该工具允许任意群触发，有 `open_conversation_id` 映射时主动群推送，缺少映射时通过当前 `sessionWebhook` 回复。
- `send_parameterized_platform_installer_package`：发送参数化平台安装包工具。工具从 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR\Output` 选择最新安装包，以该安装包打包时间为锚点，汇总打包时间往前 7 天到打包时间之间的参数化平台仓库 git 日志，生成 Markdown 改动简介，并发送本服务下载页链接；发送、下载页和任意群调用规则与中间件安装包工具一致。
- `create_private_approval_todo`：私聊审批测试工具。工具优先为当前发起人创建标题为“私聊审批测试”的钉钉工作待办，缺少发起人上下文时回退 `APPROVAL_TODO_TARGET_USER_IDS` 配置目标列表，完成日期为执行时刻 +1 天。该工具使用企业内部应用 accessToken 和工作待办接口，不再要求目标用户完成个人授权；待办点击后进入本服务 `/dingtalk/auth/work-detail/{source_id}` 详情页。
- `create_pmgo_task`：PMGO 任务创建工具。群聊 @ 机器人或私聊中明确要求创建、记录、登记、新增、提交任务/需求/问题/缺陷/工作项时调用；工具通过 HMAC 调用 PMGO 项目列表和建单接口，项目低置信度先追问一次，并给出最多 3 个相似项目供用户回复序号选择，追问后仍无法识别则放入未知产品项目。成功后群聊或私聊回复发起人任务链接，并私聊通知示例审批人 A、示例审批人 B 两名管理员。
- `create_pmgo_task_batch`：PMGO 批量任务创建工具。用户要求批量创建任务、拆分大量需求、多条需求建单或一批需求创建工作项时调用；工具先用本地 Ollama 拆分需求文本并发送 Markdown 预览。群聊预览优先提示 `@机器人 确认` 或 `@机器人 取消`，私聊预览提示直接回复 `确认` 或 `取消`；存在多个待确认任务时仍可带 `task-xxxx`，确认后才逐条创建 PMGO 工作项，最终用一条 Markdown 汇总每条任务链接。

## 钉钉工作待办审批测试

`create_private_approval_todo` 是一个普通注册工具，必须经过 `PolicyGuard` 校验，但按 L1/无需二次确认执行；当前默认组织成员和已启用配置群均可调用。它调用钉钉工作待办接口 `/v1.0/todo/users/{unionId}/tasks`，请求头使用企业内部应用 accessToken；工具会优先使用当前消息发起人的 `userId`，缺少发起人上下文时回退配置目标列表，再通过通讯录接口把目标 `userId` 转成 `unionId` 创建待办。

工作待办接口要求传入 `detailUrl`，因此待办点击后会打开本服务详情页：

- 详情页：`GET /dingtalk/auth/work-detail/{source_id}`

真实钉钉公网 API 在单元测试中必须使用 mock，不得直接调用。当前生成的工作待办详情链接使用已转发的 `/dingtalk/auth/` 前缀；兼容路由 `/dingtalk/todo/work-detail/{source_id}` 仍可用于本地或额外代理配置。已有下载页能力也需要确认 `/downloads/` 仍能转发到本服务。

钉钉应用需要申请并配置以下权限：

- 待办应用中待办写权限，用于创建工作待办。
- `qyapi_get_member`，用于通过企业通讯录接口查询目标用户 `unionId`。

## 激活码申请审批流程

激活码申请审批由本机器人和 `E:\code\example-activation-backend` 协作完成。用户可以在钉钉群聊 @ 机器人或在机器人私聊中申请激活码；Planner 只负责选择 `apply_activation_code` 工具。工具执行前仍经过 `PolicyGuard`，工具内部会先向激活码系统拉取项目列表，再结合用户原文和项目列表抽取项目、理由和数量，最后用 HMAC 签名请求激活码系统创建审批单。激活码系统负责登录态、审批权限、生成激活码和回调机器人；机器人负责申请受理提示、审批结果通知、向申请人私聊发送完整激活码，并在审批通过或拒绝后完成本次申请创建的钉钉工作待办。申请受理回复只提示示例审批人 A 审批；群聊来源会在回复里真实 @ 示例审批人 A，审批通过时优先使用申请时保存的有效 `sessionWebhook` 在群里 @ 申请人，并可按群成员配置对不在群内的审批人追加私聊提醒。

已决策流程：

- 审批人必须通过双重校验：登录账号映射到示例审批人 A 或示例审批人 B，且该账号拥有 `全部` 权限。
- 任一审批人同意即进入 `approved` 终态并生成激活码；任一审批人拒绝即进入 `rejected` 终态，不再允许另一审批人反向修改。
- 群聊 @ 和机器人私聊均可触发 `apply_activation_code`；群聊消息仍必须 @ 机器人，私聊文本可直接进入申请流程。
- 所有组织群都允许申请激活码；`config/groups.yaml` 的 `openConversationId` 映射只用于审批结果群摘要，缺少映射时仍会创建审批和待办，但结果只私聊申请人。
- 私聊申请没有 `openConversationId` 时也可以创建审批单和钉钉工作待办；申请受理、审批拒绝和审批通过摘要只通过当前私聊或申请人私聊通知，不尝试群推送。
- 群聊只回复申请受理、审批通过/拒绝、数量和插件等摘要；审批通过群摘要优先 @ 申请人，完整激活码始终只通过机器人私聊发送给原申请人。
- 数量默认 `1`，上限 `20`；有效期默认按配置为 `30` 年（`10950` 天）。
- 所有日期边界使用 `Asia/Shanghai`；申请或审批时间 `>= 18:00:00` 时按下一自然日归属，`< 18:00:00` 按当日归属。
- 群内主动提醒必须使用 `openConversationId`；私聊来源、缺少群上下文或缺少 `openConversationId` 映射的申请只走私聊通知路径，并记录审计事件。

跨系统 HMAC 约定：

- Header：`X-Yuxi-Key-Id`、`X-Yuxi-Timestamp`、`X-Yuxi-Nonce`、`X-Yuxi-Signature`。
- 签名串：`<METHOD>\n<PATH>\n<TIMESTAMP>\n<NONCE>\n<SHA256_HEX(raw_body)>`。
- 签名算法：使用共享密钥计算 HMAC-SHA256，输出十六进制摘要；接收方需校验时间偏移、nonce 重放和签名恒定时间比较。
- 日志、回复和审计不得包含完整激活码、审批 token、HMAC secret、钉钉 accessToken、`sessionWebhook` 或 AppSecret；激活码只允许脱敏显示。

建议配置项见 `.env.example` 中“激活码申请审批集成”注释块。详细流程、字段契约、PolicyGuard 约束和测试策略见 `docs/activation-code-approval-flow.md`。

## PMGO 任务创建联动

`create_pmgo_task` 是一个普通注册工具，必须经过 `ToolRegistry`、`PolicyGuard` 和审计。它只处理确定性任务创建意图：用户文本需要明确包含创建/记录/登记/新增/提交/安排/建单等动作，以及任务、需求、问题、缺陷、bug 或工作项等对象。流程咨询、查询、闲聊、低置信意图不会直接建单。

批量建单由 `create_pmgo_task_batch` 处理，适用于用户一次性提供大量需求文本并要求“批量创建任务”“拆分需求”“多条需求建单”或“一批需求创建工作项”的场景。批量工具默认认为同一批次大概率属于同一项目；项目低置信度时先追问一次项目名称，用户补充后仍低置信则预览中提示将进入未知产品项目。

执行流程：

- 工具调用 PMGO `GET /api/v1/integrations/dingtalk/projects` 拉取项目 ID 和项目名称。
- 根据用户原文和当前群聊名称做项目推断；低于 `PMGO_TASK_PROJECT_CONFIDENCE_THRESHOLD` 时创建 10 分钟追问状态，并在能找到相似项目时列出 1 到 3 个候选项目。
- 用户在追问 TTL 内可以补充项目名称，也可以回复 `1`、`2`、`3`、`选1` 等序号选择候选项目；补充后仍低置信则使用 `PMGO_TASK_UNKNOWN_PROJECT_ID`。
- 调用 PMGO `POST /api/v1/integrations/dingtalk/work-items` 创建 `TASK` 工作项，payload 包含钉钉发送人、消息、群聊/私聊来源、消息时间和推断信息。
- 成功后返回 `SESSION_REPLY` @ 发起人并附任务链接，同时发送两条 `PRIVATE_REPLY` 给示例审批人 B `example_approver_userid_b`、示例审批人 A `example_approver_userid_a`。通知失败只记录动作失败，不应再次创建 PMGO 工作项。
- 批量工具先生成拆分预览和确认任务，不直接调用 PMGO 创建接口；群聊预览消息优先提示 `@机器人 确认` / `@机器人 取消`，私聊预览消息提示 `确认` / `取消`。同一会话且当前用户只有一个未过期待确认任务时可用短回复，存在多个待确认任务时仍需带 `task-xxxx`，确认后工具以 `mode=create` 和 `batch_no` 恢复执行。
- 批量创建时每条工作项使用稳定 `externalEventId=dingtalk:<corp>:<batch_no>:<item_index>`，避免钉钉重试或重复确认导致重复建单。
- 批量创建完成后只发送一条 Markdown 群消息，按序列出成功创建的任务编号、标题和链接；如果部分失败，同一条消息中列出失败项和错误原因。

跨系统 HMAC 与激活码集成保持同一约定：`X-Yuxi-Key-Id`、`X-Yuxi-Timestamp`、`X-Yuxi-Nonce`、`X-Yuxi-Signature`，签名串为 `<METHOD>\n<PATH>\n<TIMESTAMP>\n<NONCE>\n<SHA256_HEX(raw_body)>`。日志、回复和审计不得包含 HMAC secret、钉钉 accessToken、`sessionWebhook` 或 AppSecret。

建议配置项见 `.env.example` 中“PMGO 任务创建集成”注释块。批量建单限制由 `PMGO_BATCH_TASK_MAX_ITEMS` 和 `PMGO_BATCH_TASK_MAX_TEXT_CHARS` 控制。工具触发策略见 `config/tools.yaml` 和 `docs/tools-policy-batch-notes.md`。

## PMGO 任务分配通知接口

PMGO 后端可调用机器人入站接口，把任务分配通知私聊给指定钉钉用户：

```http
POST /pmgo/notifications/task-assignment
Authorization: Bearer <PMGO_NOTIFY_TOKEN>
Content-Type: application/json
```

请求体：

```json
{
  "recipients": ["user-1", "user-2"],
  "task_no": "PMGO-123",
  "title": "补充项目周报",
  "project_name": "研发效能平台",
  "creator_name": "张三",
  "task_url": "https://pmgo.example.com/tasks/PMGO-123"
}
```

接口复用 `DingTalkActionExecutor` 的 `PRIVATE_REPLY`，逐个接收人发送 Markdown 私聊，内容包含任务编号、标题、项目、创建人和任务链接。`DINGTALK_ACTION_DRY_RUN=true` 时只返回 dry-run 结果，不访问钉钉公网；单个接收人发送失败不会阻断其他接收人，响应中的 `succeeded`、`failed` 和 `results` 会给出逐个结果。

## 外部人员名单接口

系统可提供只读接口给外部系统读取当前钉钉组织可见范围内的人员名单：

```http
GET /contacts/users
Authorization: Bearer <CONTACTS_API_TOKEN>
```

该接口默认关闭，需要在 `.env` 中显式启用：

```env
CONTACTS_API_ENABLED=true
CONTACTS_API_TOKEN=change-me-to-a-long-random-token
```

成功响应只返回总数和人员基础字段：

```json
{
  "total": 2,
  "users": [
    {"name": "张三", "userId": "0123456789"},
    {"name": "李四", "userId": "9876543210"}
  ]
}
```

安全约束：

- 未启用 `CONTACTS_API_ENABLED` 时接口不可用。
- 外部调用必须使用 `Authorization: Bearer <CONTACTS_API_TOKEN>`，不要复用 `DEBUG_TOKEN`。
- 只返回 `name` 和 `userId`，不得返回手机号、邮箱、unionId、accessToken、AppSecret 或钉钉原始敏感响应。
- 钉钉企业内部应用必须已在开发者后台开通通讯录权限，并配置可读取的通讯录范围；至少需要部门列表和部门用户基础信息相关权限。
- 接口实现应复用企业内部应用 `AppKey/AppSecret` 获取并缓存企业 access token，递归部门读取成员基础信息，日志和错误响应必须脱敏。

## 环境变量

完整样例见 `.env.example`。关键项包括：

- `PORT=16498`
- `DATABASE_URL=sqlite:///./data/bot.db`
- `DINGTALK_RECEIVE_MODE=http`
- `DINGTALK_ACTION_DRY_RUN=true`
- `OLLAMA_BASE_URL=http://127.0.0.1:11434`
- `OLLAMA_MODEL=qwen3:8b`
- `OLLAMA_CHAT_MODEL=qwen3:1.7b`
- `LANGGRAPH_CHECKPOINT_MODE=memory`
- `MEMORY_ENABLED=true`
- `MEMORY_SHORT_TERM_ENABLED=true`
- `MEMORY_LONG_TERM_PROVIDER=none`；长期记忆默认关闭，启用本地 OSS mem0 时设置为 `mem0`
- `PUBLIC_BASE_URL=http://14.22.85.30:6498`
- `MAX_UPLOAD_FILE_MB=100`
- `SECURITY_ALLOW_DEBUG_ROUTES=true`
- `CONTACTS_API_ENABLED=false`
- `CONTACTS_API_TOKEN=`
- `DINGTALK_CORP_ID=`
- `DINGTALK_TODO_AUTH_SCOPES=Todo.Todo.Write,Contact.User.Read`
- `DINGTALK_OPEN_AUTH_SDK_URL=https://cdn.jsdelivr.net/npm/dingtalk-design-libs@0.2.0/biz/openAuth/+esm`
- `APPROVAL_TODO_TARGET_USER_IDS=example_approver_userid_a,example_approver_userid_b`
- `APPROVAL_TODO_SUBJECT=私聊审批测试`
- `APPROVAL_TODO_DUE_DAYS=1`
- `APPROVAL_TODO_AUTH_STATE_TTL_SECONDS=600`
- 激活码申请审批集成：`ACTIVATION_BACKEND_*`、`ACTIVATION_CALLBACK_*`、`ACTIVATION_APPROVAL_USER_IDS`、`ACTIVATION_DEFAULT_VALID_DAYS=10950`
- PMGO 集成：`PMGO_BACKEND_*`、`PMGO_TASK_*`、`PMGO_BATCH_TASK_MAX_ITEMS`、`PMGO_BATCH_TASK_MAX_TEXT_CHARS`、`PMGO_NOTIFY_TOKEN`

## 服务内定时打包

服务启动后会在后台启动轻量定时任务，默认按本机时间每周三 `18:00` 执行两个打包任务：

- `example-middleware-platform`：先在 `E:\code\example-middleware-platform` 执行
  `git pull --ff-only`，成功后运行
  `E:\code\example-middleware-platform\installer\build_installer.ps1 -SkipVersionBump`，
  默认不自动递增安装器 `AppVersion`。
- `example-parameterized-platform`：先在 `E:\code\example-parameterized-platform` 执行
  `git pull --ff-only`，成功后检查当前服务进程是否具备管理员权限，然后使用
  MSBuild 以 `Release|AnyCPU` 编译
  `E:\code\example-parameterized-platform\SwParaPlatform2\SwParaPlatform2.csproj`，最后调用
  Inno Setup 编译器处理
  `E:\code\example-parameterized-platform\SwParaPlatform2\installer\TestSetup.iss`。

这些任务不依赖 Codex App 自动化，也不经过 LLM 工具调用链。

可通过 `.env` 覆盖：

- `INSTALLER_BUILD_SCHEDULER_ENABLED=true`
- `INSTALLER_BUILD_SCRIPT_PATH=E:\code\example-middleware-platform\installer\build_installer.ps1`
- `INSTALLER_BUILD_WORKING_DIR=E:\code\example-middleware-platform\installer`
- `INSTALLER_BUILD_WEEKDAY=2`
- `INSTALLER_BUILD_HOUR=18`
- `INSTALLER_BUILD_MINUTE=0`
- `INSTALLER_BUILD_TIMEOUT_SECONDS=3600`
- `INSTALLER_BUILD_POWERSHELL_EXECUTABLE=powershell.exe`
- `INSTALLER_BUILD_GIT_PULL_ENABLED=true`
- `INSTALLER_BUILD_GIT_REPO_DIR=E:\code\example-middleware-platform`
- `INSTALLER_BUILD_GIT_EXECUTABLE=git.exe`
- `INSTALLER_BUILD_GIT_PULL_TIMEOUT_SECONDS=300`
- `INSTALLER_BUILD_SKIP_VERSION_BUMP=true`
- `INSTALLER_BUILD_GIT_CREDENTIALS_INI_PATH=./config/git_credentials.local.ini`
- `INSTALLER_BUILD_GIT_CREDENTIALS_SECTION=gitee`
- `INSTALLER_BUILD_STATUS_PATH=./data/installer-build-status.json`
- `INSTALLER_BUILD_RUN_LOG_DIR=./logs/installer-builds`
- `INSTALLER_BUILD_CATCH_UP_ENABLED=true`
- `INSTALLER_BUILD_CATCH_UP_WINDOW_SECONDS=172800`
- `PARAMETERIZED_PLATFORM_BUILD_ENABLED=true`
- `PARAMETERIZED_PLATFORM_BUILD_ISS_PATH=E:\code\example-parameterized-platform\SwParaPlatform2\installer\TestSetup.iss`
- `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR=E:\code\example-parameterized-platform\SwParaPlatform2\installer`
- `PARAMETERIZED_PLATFORM_BUILD_TIMEOUT_SECONDS=3600`
- `PARAMETERIZED_PLATFORM_BUILD_INNO_COMPILER_EXECUTABLE=C:\Users\suma\AppData\Local\Programs\Inno Setup 6\ISCC.exe`
- `PARAMETERIZED_PLATFORM_BUILD_RELEASE_ENABLED=true`
- `PARAMETERIZED_PLATFORM_BUILD_REQUIRE_ADMIN=true`
- `PARAMETERIZED_PLATFORM_BUILD_PROJECT_PATH=E:\code\example-parameterized-platform\SwParaPlatform2\SwParaPlatform2.csproj`
- `PARAMETERIZED_PLATFORM_BUILD_PROJECT_WORKING_DIR=E:\code\example-parameterized-platform\SwParaPlatform2`
- `PARAMETERIZED_PLATFORM_BUILD_MSBUILD_EXECUTABLE=C:\Program Files\Microsoft Visual Studio\18\Community\MSBuild\Current\Bin\amd64\MSBuild.exe`
- `PARAMETERIZED_PLATFORM_BUILD_MSBUILD_CONFIGURATION=Release`
- `PARAMETERIZED_PLATFORM_BUILD_MSBUILD_PLATFORM=AnyCPU`
- `PARAMETERIZED_PLATFORM_BUILD_MSBUILD_TARGET_FRAMEWORK_ROOT_PATH=`
- `PARAMETERIZED_PLATFORM_BUILD_RELEASE_TIMEOUT_SECONDS=3600`
- `PARAMETERIZED_PLATFORM_BUILD_GIT_PULL_ENABLED=true`
- `PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR=E:\code\example-parameterized-platform`
- `PARAMETERIZED_PLATFORM_BUILD_GIT_EXECUTABLE=git.exe`
- `PARAMETERIZED_PLATFORM_BUILD_GIT_PULL_TIMEOUT_SECONDS=300`
- `PARAMETERIZED_PLATFORM_BUILD_GIT_CREDENTIALS_INI_PATH=./config/git_credentials.local.ini`
- `PARAMETERIZED_PLATFORM_BUILD_GIT_CREDENTIALS_SECTION=gitee`

安装包发送工具读取 git 日志时，如果 `*_GIT_EXECUTABLE` 使用默认 `git.exe`，服务会先查找进程
`PATH`，找不到时自动尝试 `C:\Program Files\Git\cmd\git.exe` 等常见 Windows Git 安装路径。
执行日志读取和服务内定时打包 `git pull --ff-only` 时都会附加 `safe.directory`，避免 Windows
服务账户与交互用户不同导致 Git 拒绝读取仓库。
服务内定时打包执行 `git pull --ff-only` 时，可以从本地未跟踪 ini 文件读取 Gitee HTTP 凭据。
默认文件为 `config/git_credentials.local.ini`，已加入 `.gitignore`，格式如下：

```ini
[gitee]
username = your-gitee-username
password = your-gitee-password-or-token
```

读取到凭据后，服务会通过临时 `GIT_ASKPASS` 脚本和子进程环境变量传递给 `git.exe`，并在该次
`git pull` 中禁用 Git Credential Manager 交互；不会把账号密码拼接进命令行或写入日志。

`INSTALLER_BUILD_WEEKDAY` 使用 Python 约定：周一为 `0`，周三为 `2`，周日为 `6`。
两个打包任务共用该调度时间。执行命令通过 `asyncio.create_subprocess_exec` 启动
`git.exe`、PowerShell 脚本、MSBuild 和 `ISCC.exe`，不使用 shell 字符串拼接；git 拉取失败、
管理员权限缺失、Release 编译失败、脚本路径或工作目录不存在时会记录失败并跳过该任务后续执行。
中间件平台安装器默认把 `INSTALLER_BUILD_SKIP_VERSION_BUMP=true` 转换为 PowerShell 参数
`-SkipVersionBump`，避免服务内定时打包自动改写安装器版本号；如确需恢复脚本内自动递增版本号，
可将该配置设为 `false`。

每个定时任务都会把可追踪状态写入 `INSTALLER_BUILD_STATUS_PATH`，默认是
`data/installer-build-status.json`。状态中按任务名保存 `waiting/running/succeeded/failed/disabled`、
下次计划时间、最近一次计划时间、触发来源、开始/结束时间、返回码、错误摘要、stdout/stderr 尾部和
独立运行日志路径。每次运行都会在 `INSTALLER_BUILD_RUN_LOG_DIR` 下生成单独日志，默认目录为
`logs/installer-builds/`；该日志包含 git pull、前置命令和主构建命令的开始、结束、返回码与输出。

服务启动时会检查最近一次计划时间是否在 `INSTALLER_BUILD_CATCH_UP_WINDOW_SECONDS` 窗口内且没有成功记录。
默认窗口为 172800 秒（48 小时）。如果周三 18:00 附近服务被重启、停机或调度协程未完成启动，
服务恢复后会立即以 `catch_up` 触发补跑一次；同一计划时间已有成功记录时不会重复打包。

参数化平台项目的 Release 构建会触发 COM 注册并写入 `HKEY_CLASSES_ROOT`。因此不建议把整个
服务设计成默认管理员运行，但如果启用 `PARAMETERIZED_PLATFORM_BUILD_RELEASE_ENABLED=true`
和 `PARAMETERIZED_PLATFORM_BUILD_REQUIRE_ADMIN=true`，部署该自动化的服务进程必须以管理员权限
启动。后台服务中不要使用 UAC 弹窗式临时提权；如果不能让本服务进程具备管理员权限，应拆成一个
Windows 计划任务并勾选“使用最高权限运行”。若运行环境没有把 Inno Setup 编译器加入 PATH，
请将 `PARAMETERIZED_PLATFORM_BUILD_INNO_COMPILER_EXECUTABLE` 配置为 `ISCC.exe` 的完整路径。
当前服务器已安装 .NET Framework 4.8 Developer Pack；如果其他部署环境未安装，MSBuild 可能报
`MSB3644: 找不到 .NETFramework,Version=v4.8 的引用程序集`，应安装 Developer Pack，或临时配置
`PARAMETERIZED_PLATFORM_BUILD_MSBUILD_TARGET_FRAMEWORK_ROOT_PATH` 指向已有 v4.8 引用程序集根目录。

群内用户也可以 @ 机器人要求发送中间件平台或参数化平台安装包。两个工具都会生成改动简介和下载页链接：

- 中间件安装包来源：`INSTALLER_BUILD_WORKING_DIR\Output`
- 中间件 git 日志来源：`INSTALLER_BUILD_GIT_REPO_DIR`
- 参数化平台安装包来源：`PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR\Output`
- 参数化平台 git 日志来源：`PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR`
- git 日志范围：以最新安装包打包时间为锚点，读取打包时间往前 7 天到打包时间之间的提交
- 下载页基址：`PUBLIC_BASE_URL`

工具不会再通过钉钉媒体上传发送安装包文件，也不会生成分卷。服务会为最新安装包注册下载记录并返回
`/downloads/{file_id}` 页面链接；同一版本安装包的 `file_id` 和 URL 保持稳定。下载页只展示安装包名称、
打包时间、下载次数和下载按钮，不暴露服务器真实文件路径；下载文件时访问 `/downloads/{file_id}/file`
并累计下载次数。工具可以被任意群调用，有 `open_conversation_id` 时使用群推送，缺少映射时使用当前
`sessionWebhook` 回复下载链接。

## 安全说明

- LLM 不直接执行工具。
- LangGraph 只编排状态流。
- Windows 命令只能来自白名单模板，必须使用参数 schema。
- 所有工具执行前必须经过 PolicyGuard。
- 高风险操作必须二次确认或拒绝。
- 日志和响应不得泄露 secret、accessToken、sessionWebhook 或 appSecret。
- 工作待办创建流程不得在日志、响应或审计中泄露 accessToken、appSecret 或可复用的完整敏感链接。

## 扩展说明

- 新增工具：放入 `app/tools/`，注册到 `ToolRegistry`，补充 schema、risk_level、启用状态和测试。
- 新增 LangGraph 节点：在 `app/agent/nodes.py` 写小函数，并在 `app/agent/graph.py` 接入节点和边。
- 新增钉钉动作：通过 `DingTalkActionExecutor` / `DingTalkSender` 封装，不要在业务流程中散落 `httpx.post`。

## 已知限制

- 第一版只实现 HTTP 回调，不实现 Stream 模式。
- 第一版群聊只处理文本消息。
- 主动群发需要维护 `conversationId -> openConversationId` 映射。
- 媒体上传封装已隔离在 `DingTalkMediaClient`，URL 和参数可能需要根据实际钉钉文档/联调调整。
- human-in-the-loop 第一版使用 pending task + 文本确认，后续可迁移到 LangGraph interrupt。

## 测试命令

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

## 生产部署建议

- 使用低权限 Windows 用户运行服务。
- 不要用管理员权限运行服务。
- 不要提交 `.env`。
- 使用反向代理提供 HTTPS。
- 限制 `16498` 端口访问来源。
- 配置日志轮转。
