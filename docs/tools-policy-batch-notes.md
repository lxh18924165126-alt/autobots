# M4 工具、策略与确认批次说明

本文面向 M4 工具注册、Windows 命令安全、PolicyGuard 与 ConfirmationManager 的实现、验收和交接，汇总 `docs/plan/10-tools-policy-and-windows-command.md`、`docs/plan/11-confirmation-and-dingtalk-actions.md` 中与 M4 直接相关的关键要求。原始需求以 `docs/plan/` 为准，本文只做批次说明和检查清单，不替代原文。

## 批次范围

M4 主要覆盖工具体系、安全策略和二次确认入口：

- `ToolRegistry` 启动时读取 `config/tools.yaml`，注册内置 Python 工具与 Windows command 工具，并向 LLM Prompt 只暴露安全摘要。
- Windows command 工具只能从白名单 `command_template` 渲染，参数必须先通过 schema 和危险字符校验，执行时必须使用 `shell=False`。
- `PolicyGuard` 是工具执行前的独立安全闸门，负责校验工具存在性、启用状态、用户和群权限、风险等级、二次确认、文件路径和文件类型。
- `ConfirmationManager` 负责识别 `确认`、`取消`、`确认 <task_no>`、`取消 <task_no>`，使用 DB pending task 承载 human-in-the-loop 状态；短命令只在同一会话且当前用户只有一个未过期待确认任务时自动匹配。
- 钉钉发送封装只记录接口边界；`DingTalkSender`、`DingTalkActionExecutor`、媒体上传和真实钉钉动作执行继续作为 M6 完善项。

## 工具注册

`config/tools.yaml` 中的工具定义必须包含名称、描述、类型、风险等级、启用状态、超时时间和参数 schema，并可声明 `response_target` / `response_format` 作为工具执行后的默认回复目标和格式。M4 默认工具集合包括：

- `system_status`：内置 Python 工具，查询 CPU、内存、磁盘和启动时间，风险等级 `L0`。
- `windows_service_status`：Windows command 工具，执行 `sc.exe query {{service_name}}`，风险等级 `L0`。
- `restart_windows_service`：Windows command 工具，默认 `enabled=false`，风险等级 `L3`，并设置 `requires_confirmation=true`。
- `generate_text_report`：内置 Python 工具，在 `WORKSPACE_DIR/reports` 下生成安全文件名的 txt 报告，风险等级 `L1`。
- `local_http_call`：仅作为后续本地 HTTP 工具预留，默认应保持禁用，并只允许配置中的 localhost、127.0.0.1 或内网白名单 URL。
- `test_private_reply` / `test_group_reply`：最小钉钉机器人交互 demo 工具，风险等级 `L0`，不访问外部网络、不读取敏感配置，通过工具定义驱动私聊或当前群聊回复。
- `send_demo_group_file`：最小钉钉机器人交互 demo 文件工具，风险等级 `L0`，只发送工作目录下的默认测试文件，依赖 `config/groups.yaml` 中的 `open_conversation_id` 映射，不允许从用户自然语言拼接任意文件路径。
- `create_private_approval_todo`：私聊审批测试工具，风险等级 `L1`，`requires_confirmation=false`。工具优先为当前发起人创建“私聊审批测试”钉钉工作待办，缺少发起人上下文时回退配置目标列表，完成日期为执行时刻 +1 天；工具使用企业内部应用 accessToken 和工作待办接口，不再要求目标用户完成个人授权；工作待办点击后进入本服务 `detailUrl` 详情页。
- `create_pmgo_task`：PMGO 任务创建工具，风险等级 `L1`，`requires_confirmation=false`，允许群聊 @ 和私聊触发。仅当用户明确要求创建、记录、登记、新增、提交任务/需求/问题/缺陷/工作项时可调用；咨询、查询、流程解释、闲聊和低置信创建意图必须澄清，不得直接建单。若用户文本已明确是创建类任务诉求，但 Planner 误选 `send_demo_group_file`、`send_middleware_installer_package` 或 `send_parameterized_platform_installer_package`，编排层应在进入 `PolicyGuard` 前纠偏为 `create_pmgo_task`，纠偏后仍按普通工具链继续校验、审计和执行。同一 `conversation_id + sender_staff_id` 命中未过期 `WAITING_PROJECT` 时，只有下一条仅补充项目名、项目简称或项目线索的消息属于 PMGO 建单续答，应跳过 Planner 意图识别并直接续接 `create_pmgo_task`；完整新建单请求或其他明确业务意图必须按普通新消息处理。

`ToolRegistry.list_tools_for_prompt()` 只能返回工具名、描述、参数 schema、风险等级、回复目标/格式等安全摘要，不得泄露 `command_template`、内部 URL、密钥或真实系统路径。`validate_args()` 与 `execute()` 需要先拒绝未知、禁用或参数不合规的工具，避免 Planner 看到或触发不可执行能力。

## Windows 命令安全

Windows 命令执行器的安全边界是 M4 的核心验收点：

- 严禁 `shell=True`；执行必须使用 `subprocess.run(args_list, shell=False, capture_output=True, text=True, timeout=...)`。
- 命令来源只能是配置中的 `command_template`，不能拼接用户自然语言或 LLM 原始输出。
- 参数替换只允许替换 `{{param}}` 占位符，未知占位符或缺失参数必须拒绝。
- 参数必须先通过 `args_schema` 的 regex 校验。
- 参数不得包含 `&`、`|`、`;`、反引号、`$`、`>`、`<`、换行或回车。
- stdout/stderr 返回前必须截断并脱敏，默认最长 4000 字符。
- 非 Windows 环境测试不应真实执行系统命令，可通过 mock 或返回明确平台错误完成契约验证。
- `restart_windows_service` 默认禁用，单元测试不得真实重启服务。

## PolicyGuard

`PolicyGuard` 必须在任何工具执行前运行，且调试接口也不得绕过它。策略判断至少覆盖：

- 工具不存在或 `enabled=false` 时拒绝。
- 群聊场景需要检查群是否启用；当 `SECURITY_REQUIRE_GROUP_WHITELIST=true` 时，群必须存在于 `config/groups.yaml`。
- 用户角色和 `allowed_tools` 必须匹配目标工具。
- 当前 MVP 默认把 `users."*"` 配置为 `allowed_tools: ["*"]`，表示组织内未单独配置的成员也拥有全部已启用工具的使用权限；已配置且启用的群同样使用 `allowed_tools: ["*"]`。这只放开权限匹配，不绕过工具禁用、群禁用、参数清洗、风险等级、二次确认或审计。
- 风险等级 `L4` 直接拒绝。
- 风险等级 `L3` 或工具配置 `requires_confirmation=true` 必须进入二次确认。
- 私聊发送敏感信息、群发消息、文件发送和高风险操作需要确认或拒绝，并记录审计。
- 文件发送只允许 `WORKSPACE_DIR` 下的安全路径，扩展名必须在 allowlist 内。
- 进入工具执行器前使用 `sanitized_args`，后续节点不得重新使用未清洗的原始参数。

M5 编排接入时，`evaluate_policy` 应是工具执行前的唯一入口；`execute_tool`、`/debug/run-tool` 或任何后续节点都不能直接调用 `ToolRegistry.execute()` 绕过策略。

## ConfirmationManager

M4 的确认机制采用 DB pending task + 用户文本确认，后续可在 LangGraph 中替换为 interrupt，但首版行为需要保持可测试：

- 识别 `确认`、`取消`、`确认 <task_no>` 和 `取消 <task_no>`。
- 群聊确认仍需 @ 机器人；同一会话且当前发送人只有一个未过期待确认任务时，可写成 `@机器人 确认` 或 `@机器人 取消`。系统会在确认识别前剥离开头的 @ 前缀，不让确认消息进入 LLM。
- 当前发送人在同一会话存在多个未过期待确认任务时，短命令必须拒绝并提示带 `task-xxxx` 回复，避免误确认；群聊中仍需 @ 机器人。
- pending task 写入 `tasks` 表，默认过期时间 10 分钟。
- 确认人必须是原 `senderStaffId` 或管理员。
- 确认后必须重新经过 `PolicyGuard`，但跳过 confirmation gate，防止配置或权限在等待期间变化。
- 确认后按原计划继续工具执行，并通过当前 session 或私聊返回结果。
- 取消后更新任务状态为 `CANCELLED`。
- 过期、任务不存在、确认人不匹配等情况返回清晰的用户可读提示，并记录审计摘要。

PMGO 批量任务预览在群聊中优先提示用户回复 `@机器人 确认` 或 `@机器人 取消`，私聊中提示 `确认` 或 `取消`；同时保留带 `task-xxxx` 的兼容提示，用于多个待确认任务、管理员代确认和异常排查。

## 钉钉动作边界

`docs/plan/11-confirmation-and-dingtalk-actions.md` 同时定义了钉钉发送封装，但 M4 只负责把策略和确认结果准备好。以下内容标记为 M6 继续完善：

- `DingTalkTokenClient.get_access_token()` 的 accessToken 缓存、过期前刷新和失败错误映射。
- `DingTalkSender.send_by_session_webhook()`、`send_private_message()`、`send_group_message()`。
- `upload_media()`、`send_file_to_user()`、`send_file_to_group()` 及 `sampleFile` payload。
- 群聊文件发送工具的媒体上传必须走 `POST https://oapi.dingtalk.com/media/upload`，通过 query 传入 `access_token`，multipart 字段包含 `type=file` 和 `media`；不要使用 `https://api.dingtalk.com/v1.0/robot/media/upload`。
- 上传成功后从 `media_id` 或 `mediaId` 取值，作为 `sampleFile` 的 `mediaId`，再通过 `groupMessages/send` 发送群文件。
- 媒体上传或群文件发送返回钉钉业务错误时，动作执行层应记录脱敏错误摘要，并优先通过当前 `sessionWebhook` 给出失败反馈，避免文件工具在真实群聊里静默失败。
- `DingTalkActionExecutor` 对 `ActionDirective` 的统一执行。
- 钉钉 API 错误码映射，例如 token invalid、`robot.oto.notExist`、`send.too.fast`、invalid msgKey、session expired。

M6 实现时仍必须遵守 M4 策略边界：所有文件发送、主动群发、私聊敏感信息和高风险动作在动作执行前必须已通过策略校验和必要确认。

## PMGO 任务创建工具补充

`create_pmgo_task` 是后续接入的普通工具，不绕过工具注册、策略校验、审计和动作发送边界。它通过 PMGO HMAC 集成接口查询项目和创建 `TASK` 工作项，PMGO 侧负责 HMAC timestamp、nonce 防重放和 `externalEventId` 幂等。

触发策略：

- 允许：群聊 @ 机器人或私聊中明确出现创建类动作，并且对象是任务、需求、问题、缺陷、bug 或工作项。
- 拒绝直接建单：流程咨询、看板查询、项目状态查询、普通闲聊、没有创建动词的泛泛描述、低置信意图。
- 意图纠偏：当用户文本明确表达创建、新增、记录、登记或提交任务/需求/问题/缺陷/工作项时，Planner 即使误选 `send_demo_group_file`、`send_middleware_installer_package` 或 `send_parameterized_platform_installer_package`，也应在 `PolicyGuard` 前改路由为 `create_pmgo_task`；该纠偏只修正工具选择，不放宽参数校验、权限、风险等级或审计。
- 项目低置信度：首次触发保存 `WAITING_PROJECT` 追问状态，默认 10 分钟 TTL；机器人会在能找到相似项目时给出最多 3 个候选项目，用户可补充项目名或回复 `1` / `2` / `3` / `选1` 等序号；用户补充后仍无法识别项目时使用未知产品项目。
- 项目追问续答：同一 `conversation_id + sender_staff_id` 存在未过期 `WAITING_PROJECT` 时，只有下一条仅补充项目名、项目简称、项目线索或候选序号的消息才视为项目补充，编排层应使用原始建单上下文和本轮补充内容直接构造 `create_pmgo_task` 计划，不再送 Planner 做新的意图识别。
- 追问续答排除：若本轮消息是完整的新建单请求，例如“中间件增加一条需求，支持排队机制”，或包含其他明确业务意图、查询、咨询、申请、文件发送等请求，则不得被旧 `WAITING_PROJECT` 状态吞掉，也不得直接沿用旧上下文落未知项目；状态过期、不匹配或不存在时同样按普通新消息进入 Planner。普通新消息仍可触发 PMGO 建单纠偏，项目低置信时继续追问。
- 追问续答仍是普通工具执行路径的一部分，必须继续经过工具启用检查、`PolicyGuard`、参数校验、PMGO 客户端执行、钉钉动作发送和审计，不得因为跳过 Planner 而绕过权限、策略、确认规则或审计记录。
- 私聊触发受 `PMGO_TASK_ALLOW_PRIVATE` 控制；群聊不额外要求群白名单，但仍经过工具启用、PolicyGuard、参数校验和审计。

权限策略：

- `config/policy.yaml` 中显式用户 `example_approver_userid_b` 需要包含 `create_pmgo_task` 工具白名单，保证该用户可以通过 `PolicyGuard` 权限匹配；这只表示工具授权，不绕过工具启用状态、风险策略、二次确认规则、参数清洗和审计。

发送策略：

- 创建成功后必须返回当前会话回复，群聊时 @ 原发送者，内容包含 PMGO 任务链接。
- 同时发送两条管理员私聊通知，默认示例审批人 B `example_approver_userid_b`、示例审批人 A `example_approver_userid_a`。
- 管理员通知失败只记录动作失败或审计摘要，不得再次调用 PMGO 创建工作项。

安全要求：

- `.env` 中 `PMGO_BACKEND_HMAC_SECRET` 不得写入日志、回复、异常详情或审计原文。
- PMGO payload 可包含钉钉发送者 ID、展示名、群名、消息 ID 和原始需求文本；不得包含 `sessionWebhook`、AppSecret、accessToken 或 HMAC secret。
- 单元测试使用 fake PMGO client 和 fake extractor；真实 PMGO 超时、401、500 应向用户返回可读失败说明，并保留审计事件。

## 工作待办审批工具补充

`create_private_approval_todo` 是后续接入的普通工具，不绕过 M4 的工具注册、策略校验和审计边界，但不走机器人二次确认。它的业务目标是优先给当前发起人创建“私聊审批测试”工作待办，缺少发起人上下文时回退配置目标列表，完成日期按执行时刻加 `APPROVAL_TODO_DUE_DAYS` 计算，默认 1 天。

工作待办使用企业内部应用 accessToken 调用 `/v1.0/todo/users/{unionId}/tasks`。接口必须传入 `detailUrl`，当前生成链接指向本服务 `GET /dingtalk/auth/work-detail/{source_id}` 详情页，并保留 `/dingtalk/todo/work-detail/{source_id}` 兼容路由。工具执行前会通过企业通讯录接口按目标 `userId` 查询 `unionId`。

钉钉应用需要开通：

- 待办应用中待办写权限
- `qyapi_get_member`

相关配置项：

- `DINGTALK_APP_KEY`
- `DINGTALK_APP_SECRET`
- `DINGTALK_ACCESS_TOKEN_REFRESH_SKEW_SECONDS`
- `PUBLIC_BASE_URL`
- `APPROVAL_TODO_TARGET_USER_IDS`，仅作为缺少发起人上下文时的回退目标列表
- `APPROVAL_TODO_SUBJECT`
- `APPROVAL_TODO_DUE_DAYS`

安全要求：

- 工具风险等级为 `L1`，并显式 `requires_confirmation=false`。
- `PolicyGuard` 必须先于工具执行，调试接口也不能直接执行该工具。
- 日志、响应和审计必须脱敏 `accessToken`、`appSecret` 和可复用敏感链接。
- 单元测试使用 mock 验证钉钉公网 API payload、请求头、错误映射和部分失败汇总，不得真实调用公网创建待办。

## 安全验证命令

M4 完成或回归时建议记录以下实际命令结果；未执行项不得写成已通过：

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_tool_registry.py tests/test_windows_command.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_debug_routes.py tests/test_callback_flow.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
```

策略与确认接入完成后，还应至少补充并验证三类场景：

- 允许场景：已授权用户在已启用群内执行 `system_status` 或 `windows_service_status`。
- 拒绝场景：未知工具、禁用工具、未授权用户或 `L4` 风险工具被拒绝。
- 确认场景：`restart_windows_service` 或其他 `requires_confirmation=true` 工具创建 pending task，确认后重新过策略并继续执行。

Windows 命令专项验证至少覆盖危险字符拦截、缺失占位符、参数 regex、输出截断、脱敏、超时和 `shell=False`。测试不得执行危险真实命令。

## 当前检查记录

截至 2026-06-08 文档同步检查：

- 已读取 `docs/plan/10-tools-policy-and-windows-command.md` 与 `docs/plan/11-confirmation-and-dingtalk-actions.md`，未修改计划原文。
- 已核对 `config/tools.yaml` 中 `system_status`、`windows_service_status`、`restart_windows_service`、`generate_text_report` 的 M4 工具配置。
- 已核对 `config/policy.yaml` 中 `L2`、`L3` 需要确认，`L4` 拒绝的风险策略配置。
- 已核对 `tests/test_tool_registry.py` 与 `tests/test_windows_command.py` 中已有工具摘要隐藏、禁用工具拒绝、报告生成、参数校验、危险字符拦截和 `shell=False` 断言。
- 当前 `app/tools/registry.py`、`app/tools/windows_command.py`、`app/policy/guard.py`、`app/agent/confirmation.py` 在本次检查中显示为 M4 占位说明，文档不声明这些实现已通过完整验收。

2026-06-09 补充检查：

- 已补充 ToolDefinition `response_target` / `response_format` 文档约束，用于控制工具执行后的默认回复目标和格式。
- 已补充 `test_private_reply` / `test_group_reply` demo 工具说明；该说明仅描述最小机器人交互 demo 的工具契约，不声明真实钉钉发送已联调完成。

2026-06-10 个人待办审批工具文档检查（历史记录，已被 2026-06-15 工作待办实现调整取代）：

- 已记录 `create_private_approval_todo` 的一次授权、无机器人二次确认、仍需目标用户个人授权、目标用户、默认主题和完成日期规则。
- 已明确个人待办必须使用用户个人授权 token，并点击进入钉钉官方标准待办详情；不再使用工作待办 `detailUrl`。
- 已记录授权入口、交换接口、所需钉钉权限、新增配置项和敏感信息脱敏要求。

2026-06-15 工作待办实现调整：

- `create_private_approval_todo` 已改为使用企业内部应用 accessToken 创建工作待办。
- 目标用户不再需要个人授权；工具优先使用当前发起人作为目标，通过通讯录接口查询 `unionId` 后调用 `/v1.0/todo/users/{unionId}/tasks`。
- 工作待办 `detailUrl` 指向本服务 `/dingtalk/auth/work-detail/{source_id}`，兼容保留 `/dingtalk/todo/work-detail/{source_id}` 路由。

2026-06-17 PMGO 路由与权限文档同步：

- 已记录 `create_pmgo_task` 在用户明确创建任务/需求/问题/缺陷/工作项时的确定性意图纠偏规则，用于覆盖 Planner 对 demo 文件工具或安装包工具的误选。
- 已记录 PMGO `WAITING_PROJECT` 项目追问续答契约：同一会话和用户的未过期追问状态只适用于项目名、项目简称或项目线索补充，应跳过 Planner 意图识别并直接续接 `create_pmgo_task`；完整新建单请求、其他明确业务意图、过期或不匹配状态必须按普通新消息处理，且仍走 PolicyGuard、工具链和审计。
- 已记录显式用户 `example_approver_userid_b` 需要具备 `create_pmgo_task` 工具白名单；该记录不声明主实现或测试已完成，只同步本次策略契约。

## 剩余风险

- `ToolRegistry`、`WindowsCommandExecutor`、`PolicyGuard` 和 `ConfirmationManager` 如果仍处于占位状态，现有测试会暴露导入或行为缺口；需要由主实现 Agent 完成后再运行完整验证。
- `PolicyGuard` 与 LangGraph 节点、`/debug/run-tool` 的唯一入口关系需要在 M5 编排批次继续回归，防止工具执行路径绕过策略。
- 二次确认在用户等待期间需要重新读取最新策略和任务状态，避免确认旧任务时权限或配置已经变化。
- Windows 命令模板中包含 PowerShell `-Command` 的高风险工具即使默认禁用，也需要在启用前再次评估命令参数化和审计策略。
- 文件发送和媒体上传仍属于 M6 钉钉动作完善范围；M4 只记录路径、扩展名和确认策略，不代表真实钉钉文件发送已联调成功。
