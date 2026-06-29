# 激活码申请审批

## 模块用途

用户可在钉钉群聊或私聊中申请激活码。本机器人负责识别申请、调用外部激活码系统创建审批、创建钉钉工作待办、处理审批结果回调并通知申请人。

## 入口路径

- 用户入口：钉钉群聊 @ 机器人或机器人私聊。
- 工具：`apply_activation_code`
- 工具代码：`app/tools/activation_code.py`
- 服务代码：`app/activation/service.py`
- 回调接口：`POST /activation-code/approval-result`
- 专题文档：[../activation-code-approval-flow.md](../activation-code-approval-flow.md)

## 适用角色

- 申请人：在钉钉中提交激活码申请。
- 审批人：在外部激活码系统审批。
- 管理员：配置激活码系统地址、HMAC 和审批人。

## 主要功能

- 识别激活码、授权码、注册码申请。
- 从激活码系统拉取项目列表并抽取项目、理由、数量。
- 创建外部审批请求。
- 创建钉钉工作待办。
- 审批通过后完整激活码只私聊申请人。
- 群聊只发送摘要，不公开完整激活码。
- 回调使用 HMAC 校验和 nonce 防重放。

## 操作步骤

1. 管理员配置 `ACTIVATION_BACKEND_*` 和 `ACTIVATION_CALLBACK_*`。
2. 用户在群聊 @ 机器人发送申请，例如说明项目、用途和数量。
3. 机器人受理后提示审批。
4. 审批人在外部系统完成审批。
5. 外部系统回调 `/activation-code/approval-result`。
6. 机器人按审批结果发送私聊或群摘要。

## 字段与参数说明

- `project_name`：项目名称，来自激活码系统项目列表。
- `reason`：申请理由。
- `quantity`：申请数量，默认 1，上限由工具逻辑控制。
- `request_no`：本服务生成的申请编号。
- `external_request_id`：外部系统审批请求 ID。
- HMAC 头：`X-Yuxi-Key-Id`、`X-Yuxi-Timestamp`、`X-Yuxi-Nonce`、`X-Yuxi-Signature`。

## 状态说明

- `pending`：已创建申请并等待审批。
- `approved`：审批通过，完整激活码私聊申请人。
- `rejected`：审批拒绝，通知申请人。
- `nonce_replayed`：回调 nonce 重放，拒绝。
- `invalid_hmac`：回调签名失败。

## 权限说明

- `apply_activation_code` 在工具配置中为 `L1`。
- 该工具仍经过 `PolicyGuard`。
- 审批人权限由外部激活码系统和配置共同约束。
- 完整激活码不得出现在群聊、日志、审计或文档中。

## 常见问题

- 机器人无法识别项目：补充准确项目名称、理由和数量。
- 审批后没有群消息：私聊来源或缺少 `open_conversation_id` 时可能只私聊申请人。
- 回调 401：检查 HMAC key、secret、时间窗和签名串。

## 注意事项

- 群聊申请仍必须 @ 机器人。
- 群消息只展示摘要，完整激活码只私聊。
- 日志和回复不得包含完整激活码、审批 token 或 HMAC secret。

## 暂不支持或待确认能力

- 审批页面、登录态和审批权限不在本仓库实现。
- 审批系统不可用时，本仓库无法独立完成申请。

