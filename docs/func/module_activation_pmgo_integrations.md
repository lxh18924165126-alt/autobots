# 激活码与 PMGO 集成

## 功能概述

激活码和 PMGO 都是通过 Agent 工具链接入的外部系统集成。二者都使用 HMAC 保护跨系统请求，并通过钉钉消息向用户反馈。

## 激活码流程

1. 用户在群聊 @ 或私聊中申请激活码。
2. `AgentNodes` 对明确激活码申请做确定性纠偏到 `apply_activation_code`。
3. 工具调用 `ActivationCodeApplicationService`。
4. 服务拉取项目、抽取申请字段、创建审批请求和工作待办。
5. 外部系统回调 `/activation-code/approval-result`。
6. 审批通过后完整激活码私聊申请人，群聊只发摘要。

## PMGO 流程

1. 用户明确要求创建任务、需求、问题、缺陷或工作项。
2. `AgentNodes` 纠偏到 `create_pmgo_task`。
3. 服务拉取 PMGO 项目列表并推断项目。
4. 低置信度进入追问状态，并在能找到相似项目时返回最多 3 个候选项目。
5. 成功创建 PMGO 工作项后回复链接并私聊通知管理员。
6. 如果原始钉钉消息是包含图片的 richText，服务通过钉钉图片下载器获取二进制内容，并调用 PMGO 附件上传接口挂到新工作项；PMGO 会同步生成一条工作项评论，评论中包含附件链接。附件失败只记录在工具结果和回复提示中，不回滚工作项。
7. 如果项目识别低置信进入追问状态，原始 richText 图片附件元数据会随 `pmgo_task_requests` 持久化；用户补充项目或按候选序号选择项目后继续创建时，会恢复原消息附件并上传到 PMGO。

## PMGO 批量任务流程

1. 用户在群聊 @ 机器人并明确要求批量创建任务、拆分需求、多条需求建单或一批需求创建工作项。
2. `AgentNodes` 优先纠偏到 `create_pmgo_task_batch`，普通单条建单仍走 `create_pmgo_task`。
3. 批量服务拉取 PMGO 项目列表，按同一批次同一项目推断项目；低置信度先追问项目名称。
4. 用户补充项目后仍低置信时，预览中标注确认后将进入未知产品项目。
5. 拆分器优先使用本地 Ollama 结构化输出任务标题和描述，失败时按编号、项目符号和换行段落保守拆分。
6. 工具先保存 `pmgo_task_batches` 草稿并创建确认任务，群内发送 Markdown 预览和 `@机器人 确认` / `@机器人 取消` 指令；多个待确认任务时提示带 `task-xxxx`。
7. 用户确认后同一工具以 `mode=create` 和 `batch_no` 恢复执行，逐条调用 PMGO `POST /api/v1/integrations/dingtalk/work-items`。
8. 创建完成后只发送一条 Markdown 群消息，汇总每条任务编号、标题和链接；部分失败时同一条消息列出失败项。

## PMGO 任务分配入站通知

1. PMGO 后端调用 `POST /pmgo/notifications/task-assignment`。
2. 请求使用 `Authorization: Bearer <PMGO_NOTIFY_TOKEN>` 鉴权。
3. 路由校验 `recipients`、任务编号、标题、项目、创建人和任务链接。
4. 服务构造 Markdown，并复用 `DingTalkActionExecutor` 的 `PRIVATE_REPLY` 逐个私聊接收人。
5. dry-run 配置开启时不访问钉钉公网；单个接收人失败只体现在该接收人的结果中，不阻断后续发送。

## 关键代码路径

- `app/tools/activation_code.py`
- `app/activation/service.py`
- `app/activation/client.py`
- `app/activation/extractor.py`
- `app/activation/hmac.py`
- `app/api/routes_activation_code.py`
- `app/tools/pmgo_task.py`
- `app/tools/pmgo_task_batch.py`
- `app/api/routes_pmgo.py`
- `app/pmgo/notification_schemas.py`
- `app/pmgo/service.py`
- `app/pmgo/batch_service.py`
- `app/pmgo/batch_splitter.py`
- `app/pmgo/client.py`
- `app/pmgo/extractor.py`

## 后端 API/服务

- 激活码回调：`POST /activation-code/approval-result`
- PMGO 任务分配通知：`POST /pmgo/notifications/task-assignment`
- PMGO 任务创建仍由本仓库作为客户端调用 PMGO 集成接口。
- PMGO 附件上传：`POST /api/v1/integrations/dingtalk/work-items/{workItemId}/attachments/upload?fileName=...&sourceAttachmentId=...`，请求体为图片二进制，HMAC 签名覆盖二进制 body。
- PMGO 批量任务创建不新增 PMGO 后端接口，确认后逐条复用工作项创建接口。

## 数据模型

- `activation_code_requests`
- `activation_callback_nonces`
- `pmgo_task_requests`
- `pmgo_task_batches`
- `tasks`
- `messages`
- `sessions`

## 权限与安全规则

- 工具仍经过 `PolicyGuard`。
- `create_pmgo_task_batch` 风险等级为 `L1`，预览阶段不创建外部工作项，确认后才执行真实创建。
- HMAC secret 不得出现在日志、回复或文档。
- 钉钉 richText 图片的 `downloadCode`、下载地址和 accessToken 不得写入普通日志、审计摘要或回复；Agent/工具上下文只通过附件元数据字段传递。
- 等待项目追问期间，`pmgo_task_requests.message_attachments_json` 会临时保存上传所需的附件元数据；该字段不得进入用户回复和普通日志。
- 等待项目追问期间，`pmgo_task_requests.project_candidates_json` 会临时保存最多 3 个候选项目，用于用户回复序号时映射到项目 ID。
- 完整激活码只私聊申请人。
- PMGO 通知失败不应造成重复创建工作项。
- 批量建单每条工作项使用稳定 `externalEventId=dingtalk:<corp>:<batch_no>:<item_index>`，避免钉钉重试或重复确认导致重复建单。

## 配置项

- `ACTIVATION_BACKEND_*`
- `ACTIVATION_CALLBACK_*`
- `ACTIVATION_APPROVAL_*`
- `PMGO_BACKEND_*`
- PMGO 附件上传复用 `PMGO_BACKEND_*` HMAC 配置；钉钉图片下载依赖 `DINGTALK_APP_KEY`、`DINGTALK_APP_SECRET` 和 `DINGTALK_ROBOT_CODE`。
- `PMGO_TASK_ADMIN_*`
- `PMGO_TASK_UNKNOWN_PROJECT_ID`
- `PMGO_TASK_PROJECT_CONFIDENCE_THRESHOLD`
- `PMGO_TASK_PENDING_TTL_SECONDS`
- `PMGO_BATCH_TASK_MAX_ITEMS`
- `PMGO_BATCH_TASK_MAX_TEXT_CHARS`
- `PMGO_NOTIFY_TOKEN`

## 测试路径

- `tests/test_activation_code_tool.py`
- `tests/test_activation_code_routes.py`
- `tests/test_activation_extractor.py`
- `tests/test_pmgo_task_tool.py`
- `tests/test_pmgo_batch_task_tool.py`
- `tests/test_pmgo_batch_splitter.py`
- `tests/test_pmgo_notification_routes.py`
- `tests/test_pmgo_service.py` 未发现，PMGO 覆盖集中在工具测试和服务相关测试文件中。

## 维护注意事项

- 修改 HMAC 约定需要同步外部系统。
- 修改意图识别正则需要回归误触发和漏触发场景。
- 激活码文档与外部系统契约应保持一致。
- 修改 richText 或附件上传链路时，需要回归消息解析、回调进入 Agent、PMGO 建单、附件下载失败不回滚和二进制上传签名。
- 修改批量拆分、确认或幂等字段时，需要回归预览不建单、确认后建单、部分失败重试和最终链接汇总。

## 已知限制

- 外部审批页面由激活码系统负责，不在本仓库。
- PMGO 查询、更新、关闭工作项未发现实现。

## 待确认问题

- 外部系统不可用时的重试、补偿和人工处理流程。
