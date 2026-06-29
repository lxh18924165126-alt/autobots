# 激活码申请审批流程

本文记录钉钉机器人侧接入激活码申请审批的跨系统契约。激活码生成、审批页、登录态和审批状态由 `E:\code\example-activation-backend` 负责；机器人侧负责从钉钉消息进入 Agent 流程、执行策略校验、发起签名请求、接收审批结果回调，并按来源场景通过群聊摘要或私聊摘要通知用户。完整激活码始终只通过机器人私聊发送给原申请人。

## 范围

- 钉钉群聊 @ 机器人申请激活码。
- 机器人私聊中直接向机器人申请激活码。
- 机器人从消息中提取项目、数量、申请理由、申请人和会话上下文；所有组织内群聊都允许申请激活码，群聊申请可以没有 `openConversationId`；激活码有效期首版不由用户指定。
- 激活码系统创建审批单，由授权审批人同意或拒绝。
- 审批通过后，激活码系统生成激活码并回调机器人。
- 机器人按消息来源通知申请受理和审批结果；群聊来源审批通过时优先在群里 @ 申请人发送摘要，私聊来源只发当前私聊或申请人私聊。
- 审批通过后，机器人私聊申请人发送完整激活码。

不在本文范围内：绕过机器人直接生成激活码、在群里公开完整激活码、跳过审批人登录和权限校验。

## 主流程

1. 用户在群内 @ 机器人或在机器人私聊中申请激活码，未明确数量时默认 `1`，数量上限 `20`。
2. 机器人 Planner 只能输出结构化 Plan 并选择 `apply_activation_code`；真实申请动作必须通过注册工具执行。编排层必须保留确定性兜底：当用户原文明确表达申请“激活码”“授权码”或“注册码”（例如“来个参数化激活码”）时，即使 Planner 误选 `send_parameterized_platform_installer_package` 或 `send_middleware_installer_package`，也应在进入 `PolicyGuard` 前强制改路由到 `apply_activation_code`。
3. 工具执行前必须经过 `PolicyGuard`，校验用户、工具白名单、风险等级和必要确认；群聊来源还必须校验群白名单和群工具权限。
4. 工具先通过 HMAC 从激活码系统拉取项目列表并排除 `全部`，再结合用户原文、申请人和项目列表进行结构化抽取；抽取失败会做一次修复重试，仍失败则提示用户补充项目、理由和数量。
5. 机器人按 HMAC 契约向激活码系统发送审批申请，请求体至少包含 `request_no`、申请人钉钉 ID、来源类型、项目、理由、数量、默认有效期、申请时间和回调地址；群聊来源必须包含群 `conversationId`，但可以不包含 `openConversationId`。
6. 激活码系统创建 `PENDING` 审批单，并把审批链接返回给机器人。
7. 机器人为示例审批人 A、示例审批人 B 创建钉钉工作待办，并在当前会话回复“已收到激活码申请，已通知示例审批人 A 审批。”；群聊来源通过 `sessionWebhook` 回复并在 `at_user_ids` 中携带示例审批人 A 的钉钉用户 ID，私聊来源只回复当前私聊。
8. 任一审批人同意后，激活码系统生成激活码并回调机器人；任一审批人拒绝后，激活码系统回调拒绝结果。
9. 机器人校验回调 HMAC、幂等处理 `request_no`，写审计日志。
10. 群聊来源审批通过时，机器人优先使用申请时保存的有效 `sessionWebhook` 在群里 @ 申请人发送摘要“已通过，激活码已私聊发送”，并私聊原申请人完整激活码；没有有效 `sessionWebhook` 但存在 `openConversationId` 时降级为主动群摘要。审批拒绝时发送群拒绝摘要。私聊来源审批通过或拒绝时，只通过当前私聊或申请人私聊发送摘要，不尝试群推送；审批通过时仍只私聊原申请人完整激活码。
11. 审批通过或拒绝通知成功后，机器人使用已保存的审批人 `union_id` 和钉钉 `task_id` 调用工作待办更新接口，把本次审批创建的待办标记为完成；重复回调只补偿未完成的待办，不重复发码。

## 已决策规则

- 审批人双重校验：激活码系统登录账号必须映射到示例审批人 A 或示例审批人 B，并且账号权限包含 `全部`。
- 终态规则：任一审批人同意即 `approved`，任一审批人拒绝即 `rejected`；终态后再次审批只能返回当前状态，不得重新生成或撤销激活码。
- 触发入口：群聊 @ 和机器人私聊均可触发 `apply_activation_code`；群聊消息必须 @ 机器人，私聊文本可直接进入申请流程。
- 意图兜底：明确申请“激活码/授权码/注册码”的消息优先路由到 `apply_activation_code`，并可覆盖 Planner 对安装包工具的误判；“激活码申请流程是什么”“怎么申请授权码”等流程咨询、说明查询或知识问答不应触发真实申请工具，应走闲聊/答疑或澄清路径。
- 通知策略：群聊只发送申请和审批摘要，申请受理回复只提示示例审批人 A，审批通过群摘要需要 @ 申请人；私聊申请的申请受理、审批拒绝和审批通过摘要只发送到当前私聊或申请人私聊；完整激活码只通过机器人私聊发送给原申请人。
- 数量规则：默认 `1`，最大 `20`，超过上限应拒绝或提示用户修正。
- 有效期规则：首版不接受用户指定，机器人默认发送 `10950` 天，按激活码系统实际生成逻辑转换为到期时间。
- 时间规则：所有业务日期和边界判断使用 `Asia/Shanghai`；时间 `>= 18:00:00` 时按下一自然日归属，`< 18:00:00` 按当日归属。

## 跨系统 HMAC

机器人请求激活码系统、激活码系统回调机器人都使用同一类 HMAC 契约。

Header：

- `X-Yuxi-Timestamp`：Unix 秒级时间戳。
- `X-Yuxi-Key-Id`：密钥标识，支持后续轮换。
- `X-Yuxi-Nonce`：一次性随机串，接收方需在有效窗口内防重放。
- `X-Yuxi-Signature`：HMAC-SHA256 十六进制摘要。

签名串：

```text
<METHOD>
<PATH>
<TIMESTAMP>
<NONCE>
<SHA256_HEX(raw_body)>
```

校验要求：

- `METHOD` 使用大写 HTTP 方法，例如 `POST`。
- `PATH` 使用不含协议、域名和 query 的请求路径；如后续需要 query，必须先约定规范化规则。
- `raw_body` 必须使用请求原始字节计算 SHA256，不能对 JSON 重新序列化后再签名。
- 时间偏移建议默认不超过 `300` 秒。
- 使用恒定时间比较签名。
- HMAC secret 只能来自环境变量或安全配置，不得写入源码、日志、文档示例真实值或响应。

## PolicyGuard 和权限边界

- 激活码申请工具必须作为普通工具注册到 `ToolRegistry`，不能由路由、LLM 层或调试接口直接调用外部系统。
- Planner 只能决定意图和参数，不能直接执行 HTTP 请求、生成激活码或发送钉钉消息。
- `PolicyGuard` 至少校验申请人、工具名、风险等级和是否允许当前来源触发；`apply_activation_code` 允许任意组织群触发，仍受申请人权限、显式禁用群、风险等级和工具白名单约束。项目、理由、数量上限由工具在拉取项目列表后校验。
- 申请高数量、敏感插件或跨群主动通知时，可以提高风险等级并进入二次确认。
- `/debug/plan` 只能生成计划和策略判断；如果后续增加 `/debug/run-tool` 调试该工具，也必须经过 `PolicyGuard`。

## openConversationId 和消息策略

- 当前群内即时回复优先使用钉钉回调中的 `sessionWebhook`。
- 群聊申请不要求 `config/groups.yaml` 中维护 `conversationId -> open_conversation_id` 映射；有映射时审批结果回调可以发送群摘要，没有映射时只通知申请人私聊。
- 主动群提醒必须使用 `openConversationId`。
- 不得把回调里的普通 `conversationId` 硬当成 `openConversationId`。
- 群聊申请受理回复必须使用 `SESSION_REPLY` 的 `at_user_ids` 真实 @ 示例审批人 A，不只是在文本里写姓名。
- 如需判断示例审批人 A、示例审批人 B 是否在群内，应在 `config/groups.yaml` 对应群配置中维护 `member_user_ids`。未能确认在群内的审批人，机器人会追加私聊提醒；私聊来源申请不执行这类群成员判断和审批人私聊补充通知。
- 审批回调通常没有可用 `sessionWebhook`，因此群聊来源的审批结果群摘要依赖 `openConversationId`；缺少映射时应记录审计并停止尝试群推送。
- 审批通过的群摘要如果能找到申请人会话中未过期的 `sessionWebhook`，应优先走 `SESSION_REPLY` 并在 `at_user_ids` 中携带申请人钉钉用户 ID，实现真实 @；找不到有效 `sessionWebhook` 时再使用 `openConversationId` 主动群发。
- 私聊申请无 `openConversationId` 时也可以创建审批单和钉钉工作待办；申请受理、审批拒绝和审批通过摘要只通过当前私聊或申请人私聊通知，不尝试群推送。
- 完整激活码只允许发送到申请人的私聊，不允许出现在群聊、下载页、审计明文或错误响应中。
- 审批终态后应完成机器人创建的审批待办；待办完成失败只记录到本地申请记录，不能阻断已完成审批的结果通知。

## 审计和脱敏

必须记录：

- 申请消息 `msgId`、`request_no`、申请人、来源类型、群 ID 或私聊会话 ID、项目、数量、有效期、策略结果和耗时。
- 发送到激活码系统的请求摘要、HMAC 校验结果、审批状态变化和回调处理结果。
- 私聊发送是否成功、群提醒是否成功、缺少 `openConversationId`、私聊来源跳过群推送等原因。
- 审批待办完成状态，包括成功、缺少 `union_id/task_id`、钉钉接口错误摘要等。

不得记录：

- 完整激活码。
- 审批 token、HMAC secret、钉钉 accessToken、AppSecret、`sessionWebhook`。
- 激活码系统返回的完整敏感响应体。

脱敏建议：激活码只显示前后少量字符，例如 `ABCDE-***-12345`；审批 token 和 secret 一律显示为 `[REDACTED]`。

## 配置建议

机器人侧建议配置项如下，实际名称以代码实现为准：

- `ACTIVATION_BACKEND_BASE_URL`：激活码系统内网或反向代理地址。
- `ACTIVATION_BACKEND_HMAC_KEY_ID` / `ACTIVATION_BACKEND_HMAC_SECRET`：机器人请求激活码系统使用的 key id 和 secret。
- `ACTIVATION_CALLBACK_HMAC_KEY_ID` / `ACTIVATION_CALLBACK_HMAC_SECRET`：激活码系统回调机器人使用的 key id 和 secret。
- `ACTIVATION_RESULT_CALLBACK_URL`：机器人传给激活码系统的审批结果回调地址；为空时默认使用 `PUBLIC_BASE_URL/activation-code/approval-result`。如果公网入口只代理审批页而不代理机器人回调，应配置为激活码系统可访问的内网或本机地址。
- `ACTIVATION_APPROVAL_USER_IDS` / `ACTIVATION_APPROVAL_DISPLAY_NAMES`：钉钉待办审批人配置。
- `ACTIVATION_DEFAULT_VALID_DAYS`：默认有效期天数，首版为 `10950`。
- `ACTIVATION_HMAC_TIME_WINDOW_SECONDS`：时间戳允许偏移，默认 `300`。

本地开发和 Windows 服务部署时必须同时完成两侧配置：

- 机器人侧必须配置 `ACTIVATION_BACKEND_BASE_URL`，指向激活码系统可访问的 HTTP 地址；Windows 服务环境下不要依赖交互式终端临时环境变量。
- 机器人请求激活码系统时，机器人侧的 `ACTIVATION_BACKEND_HMAC_KEY_ID` / `ACTIVATION_BACKEND_HMAC_SECRET` 必须与激活码系统接收机器人请求的 `YUXI_*` HMAC 配置一致。
- 激活码系统回调机器人时，机器人侧的 `ACTIVATION_CALLBACK_HMAC_KEY_ID` / `ACTIVATION_CALLBACK_HMAC_SECRET` 必须与激活码系统发送回调使用的 `YUXI_*` HMAC 配置一致。
- 机器人侧可以配置 `ACTIVATION_RESULT_CALLBACK_URL` 为内网地址，例如同机部署时使用 `http://127.0.0.1:16498/activation-code/approval-result`，避免激活码系统回调走只服务钉钉页面的公网反向代理导致 404。
- 激活码系统必须配置 `YUXI_ACTIVATION_PUBLIC_BASE_URL`，用于生成钉钉待办打开的审批页地址。该值必须是钉钉客户端可访问的 `http` 或 `https` 绝对地址，不能使用相对路径；本机反向代理环境下应指向保留 `/py/activation_approval/...` 路由的公网入口。
- 双向 HMAC 的 key id 和 secret 可以相同，也可以按方向拆分；无论哪种方式，都必须在两边成对配置，且不得把真实 secret 写入仓库、日志或文档。
- 激活码系统支持在启动时自动加载仓库根目录 `.env` 和 `netapp/.env` 中的 `YUXI_*` 配置，且不会覆盖系统环境变量；生产 Windows 服务可优先使用系统环境变量，开发环境可使用 `.env` 文件。

## 部署排障提示

- 私聊或群聊申请已经进入 `apply_activation_code` 工具，但拉取项目列表失败时，优先检查 `ACTIVATION_BACKEND_BASE_URL`、机器人到激活码系统网络连通性，以及双向 HMAC 配置是否成对匹配。
- 已创建待办但点击审批页出现 `404 Not Found` 时，优先检查激活码系统 `YUXI_ACTIVATION_PUBLIC_BASE_URL` 是否为空、是否误配为不可访问的公网 `6006` 端口，或反向代理是否保留 `/py/activation_approval/<request_id>` 路径。
- 审批通过但机器人没有私聊发送激活码时，先检查激活码系统 `callback_outbox` 是否存在 `HTTP Error 404`；如存在，通常是 `ACTIVATION_RESULT_CALLBACK_URL` 指向了错误公网入口，应改为机器人服务可访问的内网地址后重试 outbox。
- 如果激活码系统返回 HTTP 错误，机器人侧应保留后端响应中的 `msg` 到错误详情 `details.response_msg`，用于定位如 HMAC key id 缺失、secret 缺失、签名不匹配、时间戳过期等部署问题。
- 排障日志只能记录错误摘要、HTTP 状态码、`request_no`、`tool_name` 和脱敏后的配置状态；不得输出 HMAC secret、钉钉 token、完整回调 URL 或完整激活码。

## 测试策略

机器人仓库验证命令：

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

建议测试覆盖：

- HMAC 成功、签名错误、时间戳过期、nonce 重放。
- 项目列表抽取成功、抽取输出修复重试、抽取失败澄清。
- `PolicyGuard` 允许、拒绝和需要确认三类路径。
- 数量默认 `1`、数量超过 `20` 被拒绝。
- `Asia/Shanghai` 下 `18:00` 前后归属日计算。
- 意图路由兜底：当 Planner 错选 `send_parameterized_platform_installer_package` 或 `send_middleware_installer_package`，但用户原文是“来个参数化激活码”等明确申请激活码表达时，编排层必须改为 `apply_activation_code` 后再进入 `PolicyGuard`。
- 流程咨询负例：当用户询问“激活码申请流程是什么”“怎么申请授权码”等流程说明时，不得触发 `apply_activation_code`，也不得误发安装包。
- 群聊 @ 和机器人私聊均能触发 `apply_activation_code`。
- 群聊申请无 `openConversationId` 映射时也能创建审批和待办；审批通过时有有效 `sessionWebhook` 则群内 @ 申请人，有映射时审批通过或拒绝只群发摘要，完整激活码只进入私聊动作。
- 私聊申请无 `openConversationId` 时仍可创建审批和待办，受理、拒绝和通过结果只走私聊通知，不主动群发。
- 缺少 `openConversationId` 时不主动群发，并记录降级审计。
- 回调重复到达时保持幂等，不重复私聊发码。
- 审批通过和拒绝终态后都会完成已创建的钉钉工作待办，重复回调不重复完成已完成待办。
