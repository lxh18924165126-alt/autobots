# 个人待办审批工具设计

## 背景

用户希望新增一个审批工具，当前首版功能固定为：使用钉钉个人待办接口，为 `example_approver_userid_a` 和 `example_approver_userid_b` 创建内容为“私聊审批测试”的待办，完成日期为执行时刻 1 天后。点击待办时必须进入钉钉官方标准待办详情页，而不是打开本服务自定义 `detailUrl` 页面。

钉钉接口边界如下：

- 工作待办接口 `/v1.0/todo/users/{unionId}/tasks` 必须带 `detailUrl`，点击后打开调用方传入页面，不满足本需求。
- 个人待办接口 `/v1.0/todo/users/me/personalTasks` 会进入钉钉官方标准待办详情，但必须使用目标用户个人授权 `accessToken`。
- 用户个人授权通过统一授权套件获取 `authCode`，后端再调用 `/v1.0/oauth2/userAccessToken` 换取并刷新用户 token。

参考资料：

- https://open.dingtalk.com/document/development/api-createpersonaltodotask
- https://open.dingtalk.com/document/development/obtain-user-token
- https://open-dingtalk.github.io/developerpedia/docs/develop/permission/token/jsapi/get_user_app_token_jsapi/

## 目标

新增工具 `create_private_approval_todo`，由当前 Agent 工具链、`PolicyGuard`、审计和钉钉动作发送边界统一管理。

首版工具行为固定：

- 目标用户：`example_approver_userid_a`、`example_approver_userid_b`。
- 标题和描述：`私聊审批测试`。
- 截止时间：执行时刻 + 1 天，写入 `dueTime` 毫秒时间戳。
- 调用钉钉个人待办接口，不传 `detailUrl`。
- 每个目标用户需要已完成个人授权；未授权时返回授权链接并提示等待授权后重试。

## 非目标

- 不实现通用审批流、表单审批、审批同意/拒绝状态回写。
- 不把工作待办伪装成个人待办。
- 不在源码、日志、配置或回复中暴露 access token、refresh token、app secret、完整授权 code。
- 不绕过 `PolicyGuard` 直接从路由或调试接口执行待办创建。

## 配置

新增配置项：

- `DINGTALK_CORP_ID`：统一授权套件 `openAuth` 所需企业 ID。
- `DINGTALK_TODO_AUTH_SCOPES`：默认 `Todo.Todo.Write,Contact.User.Read`。
- `APPROVAL_TODO_TARGET_USER_IDS`：默认 `example_approver_userid_a,example_approver_userid_b`。
- `APPROVAL_TODO_SUBJECT`：默认 `私聊审批测试`。
- `APPROVAL_TODO_DUE_DAYS`：默认 `1`。

已有 `DINGTALK_APP_KEY` / `DINGTALK_APP_SECRET` 作为 OAuth `clientId` / `clientSecret` 使用。

## 存储

新增表 `dingtalk_user_authorizations`：

- `id`
- `user_id`，钉钉企业内 userId，唯一索引
- `union_id`，授权用户 unionId
- `open_id`
- `corp_id`
- `scopes`
- `access_token_encrypted_or_raw_dev`
- `refresh_token_encrypted_or_raw_dev`
- `access_token_expires_at`
- `refresh_token_expires_at`
- `last_authorized_at`
- `created_at`
- `updated_at`

MVP 延续现有 session webhook 存储模式：开发环境可以原值保存，日志和响应必须脱敏；字段名保留 `encrypted_or_raw_dev`，为生产加密预留空间。

新增表 `dingtalk_auth_states`：

- `id`
- `state`，随机值，唯一索引
- `target_user_id`
- `scopes`
- `status`：`PENDING` / `USED` / `EXPIRED` / `FAILED`
- `created_at`
- `expires_at`
- `used_at`
- `error_message`

用途是防 CSRF、防错绑用户，并允许授权链接带目标用户上下文。

## 授权路由

新增路由模块 `app/api/routes_dingtalk_auth.py`。

`GET /dingtalk/auth/todo/{target_user_id}`：

- 校验 `target_user_id` 是否在配置允许列表中。
- 创建短期 `state`。
- 返回一个极简 HTML 页面，在钉钉内调用授权组件 `openAuth`：
  - `clientId = DINGTALK_APP_KEY`
  - `corpId = DINGTALK_CORP_ID`
  - `rpcScope = DINGTALK_TODO_AUTH_SCOPES`
  - `fieldScope = ""`
  - `type = 0`
- 授权成功后把 `authCode` 和 `state` POST 到后端交换接口。

`POST /dingtalk/auth/todo/exchange`：

- 入参：`target_user_id`、`state`、`auth_code`。
- 校验 state 存在、未过期、未使用、目标用户一致。
- 调用 `/v1.0/oauth2/userAccessToken` 换取用户 token。
- 调用 `/v1.0/contact/users/me` 获取授权用户 `unionId/openId`。
- 使用企业 access token 调 `/topapi/v2/user/get` 获取 `target_user_id` 对应 `unionId`。
- 只有授权用户 `unionId` 等于目标用户 `unionId` 时才保存 token。
- 标记 state 为 `USED`，返回授权成功页面。

## 钉钉客户端

新增 `app/dingtalk/user_auth.py`：

- `DingTalkUserAccessTokenClient.exchange_auth_code(auth_code)`
- `DingTalkUserAccessTokenClient.refresh_user_token(refresh_token)`

新增 `app/dingtalk/todo.py`：

- `DingTalkPersonalTodoClient.create_personal_task(access_token, subject, description, due_time_ms)`
- 调用 `POST https://api.dingtalk.com/v1.0/todo/users/me/personalTasks`
- 请求头使用用户个人 `x-acs-dingtalk-access-token`
- 响应只返回 `taskId`、`createdTime`、`requestId` 等非敏感摘要

新增一个用户详情方法，优先复用现有企业 token 客户端：

- 个人 token：`GET /v1.0/contact/users/me`
- 企业 token：`POST /topapi/v2/user/get?access_token=...`

## 工具行为

新增 `app/tools/approval_todo.py`。

工具 `create_private_approval_todo` 执行步骤：

1. 读取配置中的目标用户、标题、到期天数。
2. 对每个目标用户读取授权记录。
3. 授权缺失或 refresh token 不可用：
   - 生成授权链接。
   - 返回 `ok=False`，`error_code=TODO_AUTH_REQUIRED`。
   - 建议动作：给缺授权目标用户私聊授权链接；当前会话回复等待授权后重试。
4. 授权存在但 access token 即将过期：
   - 用 refresh token 刷新。
   - 更新授权记录。
5. 调用个人待办接口创建任务。
6. 汇总每个用户的 `task_id`、状态和错误摘要。

工具风险级别设为 `L2`，`requires_confirmation=true`。原因：它会以目标用户个人授权身份创建待办，属于主动写入用户个人数据。

## 策略

`config/tools.yaml` 新增工具定义：

- `name: create_private_approval_todo`
- `type: python_function`
- `risk_level: L2`
- `requires_confirmation: true`
- `response_target: current_session`
- `response_format: markdown`

`config/policy.yaml` 和 `config/groups.yaml` 只给需要测试的管理员或指定群开放，不加入默认 `users."*"`。

## 审计与脱敏

工具执行需要记录：

- 触发用户
- 目标用户列表
- 是否需要授权
- 成功创建的 taskId
- 钉钉错误码、requestId

不得记录：

- accessToken
- refreshToken
- authCode
- appSecret
- 完整授权链接中可复用的敏感参数

## 测试

按 TDD 增加测试：

- 授权 state 仓库：创建、过期、使用、错目标拒绝。
- 用户授权仓库：upsert、按 userId 查询、过期判断。
- 用户 token 客户端：授权码换 token、refresh token、错误映射。
- 个人待办客户端：payload、请求头、业务错误映射。
- 授权交换路由：state 校验、unionId 防错绑、保存 token。
- 审批工具：未授权返回授权链接、已授权创建两个个人待办、token 过期刷新、部分失败汇总。
- PolicyGuard：未授权用户拒绝，允许用户需要确认。

验证命令：

- `pytest`
- `ruff check .`

如没有本地钉钉真实用户授权 token，真实个人待办创建只能通过 mock 覆盖；最终人工验收需要两个目标用户各自点击授权链接后再触发工具。

## 文档同步

实现时同步更新：

- `README.md`：增加个人待办审批工具、授权步骤、权限要求、使用方式。
- `docs/tools-policy-batch-notes.md`：增加 L2 待办工具、个人 token、二次确认和审计说明。
- 如新增路由较多，补充 `docs/dingtalk-storage-batch-notes.md` 或新建专题文档说明授权流程。

## 验收标准

- 未授权目标用户触发工具时，不创建工作待办，返回清晰授权链接。
- 两个目标用户完成授权后，工具通过 `/v1.0/todo/users/me/personalTasks` 创建个人待办。
- 待办点击进入钉钉官方标准待办详情页。
- 所有工具执行先经过 `PolicyGuard`，L2 需要二次确认。
- 单元测试不调用钉钉公网 API，所有钉钉 API 使用 mock。
- 日志、响应、审计均不暴露 token、secret、authCode。
