# 钉钉工作待办审批测试说明

本文记录 `create_private_approval_todo` 私聊审批测试工具当前采用的钉钉工作待办实现。文件名沿用早期个人待办授权文档路径；当前行为已不再依赖目标用户个人授权。

## 当前行为

`create_private_approval_todo` 用于创建固定标题的钉钉工作待办测试任务：

- 目标用户：优先使用当前消息发起人；缺少发起人上下文时回退 `APPROVAL_TODO_TARGET_USER_IDS`
- 待办标题和描述：`私聊审批测试`
- 完成日期：执行时刻 +1 天，写入工作待办接口的 `dueTime`
- 待办详情：点击进入本服务 `GET /dingtalk/auth/work-detail/{source_id}` 页面

工具调用钉钉工作待办接口 `/v1.0/todo/users/{unionId}/tasks`，请求头使用企业内部应用 accessToken。工具会先确定目标 `userId`，再通过企业通讯录接口查询 `unionId` 创建待办。目标用户不需要再打开授权页，也不需要保存个人 accessToken / refreshToken。

## 钉钉权限

钉钉应用需要开通以下权限：

- 待办应用中待办写权限：创建工作待办。
- `qyapi_get_member`：通过企业接口查询目标用户信息，获取目标用户 `unionId`。

不再要求目标用户完成 `Todo.Todo.Write` 个人授权；保留的授权路由只作为历史兼容入口，工具执行链路不再调用。

## 配置项

当前工作待办实现使用以下配置项：

- `DINGTALK_APP_KEY`、`DINGTALK_APP_SECRET`：用于获取企业内部应用 accessToken。
- `DINGTALK_ACCESS_TOKEN_REFRESH_SKEW_SECONDS`：企业 accessToken 缓存刷新提前量。
- `PUBLIC_BASE_URL`：生成工作待办 `detailUrl` 的公网基址。
- `APPROVAL_TODO_TARGET_USER_IDS`：缺少当前发起人上下文时的回退目标用户列表，默认 `example_approver_userid_a,example_approver_userid_b`。
- `APPROVAL_TODO_SUBJECT`：待办标题和描述，默认 `私聊审批测试`。
- `APPROVAL_TODO_DUE_DAYS`：完成日期偏移天数，默认 `1`。

`DINGTALK_CORP_ID`、`DINGTALK_TODO_AUTH_SCOPES`、`DINGTALK_OPEN_AUTH_SDK_URL` 和 `APPROVAL_TODO_AUTH_STATE_TTL_SECONDS` 是早期个人授权流程留下的兼容配置；当前工作待办工具不依赖它们。

## 执行流程

工具执行时按目标用户逐个处理：

1. 优先读取当前消息发起人 `user_id`；缺少时读取配置中的回退目标用户、标题和完成日期配置。
2. 使用企业 accessToken 调通讯录接口查询目标用户 `unionId`。
3. 生成 `sourceId` 和本服务工作待办详情页 `detailUrl`。
4. 使用企业 accessToken 调 `/v1.0/todo/users/{unionId}/tasks` 创建工作待办。
5. 汇总每个目标用户的创建状态、`taskId`、`requestId` 和错误摘要。

工具经 `PolicyGuard` 放行后直接执行，不创建 `PENDING_CONFIRMATION`，回复中不应出现 `确认 task-`。

## 安全要求

- `create_private_approval_todo` 必须作为普通工具接入 `ToolRegistry`，执行前必须经过 `PolicyGuard`。
- 工具风险等级为 `L1`，`requires_confirmation=false`；不进入机器人二次确认流程，但仍必须经过 `PolicyGuard`、白名单和审计。
- 企业 accessToken、`appSecret`、完整敏感链接不得出现在日志、响应或审计明文中。
- 工具不加入默认 `users."*"` 权限，只允许显式配置的用户或群调用。
- 单元测试必须使用 mock 覆盖钉钉公网 API，不得真实调用钉钉创建待办或查询通讯录。

## 验收关注点

- 目标用户无需个人授权，工具直接创建工作待办。
- 有发起人上下文时只为当前发起人创建 1 个工作待办；缺少上下文时可按回退目标列表创建多个工作待办。
- 工作待办 payload 包含 `sourceId`、`creatorId`、`executorIds`、`dueTime` 和必填 `detailUrl`。
- `PUBLIC_BASE_URL/dingtalk/auth/work-detail/{source_id}` 返回 HTML，而不是 nginx 404。
- 工具执行链路经过 `PolicyGuard`，且不会触发机器人二次确认。
- 测试覆盖工作待办 payload、企业 accessToken 请求头、通讯录 unionId 查询、部分失败汇总和敏感信息脱敏。
