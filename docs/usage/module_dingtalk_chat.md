# 钉钉机器人交互

## 模块用途

通过钉钉群聊或机器人单聊接收自然语言指令，触发 LLM 计划、策略校验、工具执行和钉钉回复。

## 入口路径

- 主要回调：`POST /robot/chat`
- 代理兼容：`POST /chat`
- 钉钉应用路由：`POST /dingtalk/callback`
- 探针：`GET /robot/chat`、`GET /chat`
- 代码路径：`app/api/routes_robot.py`、`app/api/routes_dingtalk.py`、`app/dingtalk/receiver.py`

## 适用角色

- 普通用户：在钉钉中向机器人发指令。
- 群管理员：确认群已配置白名单和 `open_conversation_id`。
- 运维人员：检查回调验签、日志、去重和 dry-run 状态。

## 主要功能

- 群聊 @ 机器人处理文本指令。
- 机器人私聊直接处理文本指令。
- 使用 `msgId` 去重，避免钉钉重试重复执行。
- 记录消息和会话。
- 支持确认命令：群聊中仍需 @ 机器人；同一会话且当前用户只有一个未过期待确认任务时，群聊可回复 `@机器人 确认` 或 `@机器人 取消`，私聊可直接回复 `确认` 或 `取消`。存在多个待确认任务时，需按提示带上 `task-xxxx`。
- 根据工具配置回复当前会话、私聊或群推送。

## 操作步骤

1. 在钉钉开发者后台配置 HTTP 回调到 `/robot/chat`。
2. 在 `.env` 中配置钉钉应用凭据和签名校验。
3. 在 `config/groups.yaml` 配置群和 `open_conversation_id`。
4. 在群聊中 @ 机器人并发送文本，例如“查一下系统状态”。
5. 如返回需要确认，群聊中按提示 @ 机器人回复确认或取消，私聊中直接回复确认或取消；如果提示存在多个待确认任务，则按提示带上 `task-xxxx`。

## 字段与参数说明

- `conversationId`：回调中的会话 ID，用于消息、会话和群权限判断。
- `openConversationId`：主动群推送使用的开放会话 ID，需要配置维护。
- `senderStaffId`：用户身份，用于用户权限判断。
- `sessionWebhook`：当前会话快速回复地址，应脱敏，不应写入日志或文档。
- `sessionWebhookExpiredTime`：快速回复过期时间。
- `isInAtList`：群消息是否 @ 机器人。

## 状态说明

- 重复消息：返回 `duplicate=true`，不再进入 Agent。
- 群聊未 @：保存消息后返回忽略，不进入 LLM 和工具执行。
- 非文本消息：返回暂不支持提示。
- 空文本：返回“请提供指令内容”。
- 需要二次确认：创建 `PENDING_CONFIRMATION` 任务。
- 短确认匹配：只在同一会话、当前发送人且只有一个未过期 `PENDING_CONFIRMATION` 任务时生效。

## 权限说明

- 群聊受 `SECURITY_REQUIRE_GROUP_WHITELIST`、`config/groups.yaml` 和 `config/policy.yaml` 控制。
- 用户受 `config/policy.yaml` 控制。
- 工具执行前必须经过 `PolicyGuard`。

## 常见问题

- 群里发了消息但机器人不回：确认是否 @ 机器人、群是否启用、是否仍处于 dry-run。
- 私聊不生效：确认文本是否可解析为工具意图，检查日志和 `/debug/langgraph`。
- 群推送失败：确认配置的是 `open_conversation_id`，不是普通 `conversationId`。

## 注意事项

- 生产环境不要关闭钉钉回调签名校验。
- 群聊首版只处理文本消息。
- 不要把 `sessionWebhook` 复制到文档、日志或聊天回复。

## 暂不支持或待确认能力

- 群聊文件、语音、视频入站暂不支持。
- Stream 模式未实现。
- `audit_node()` 是否已实际持久化审计日志需要后续确认。
