# 钉钉接入与动作执行

## 功能概述

钉钉模块负责入站回调、签名校验、消息模型、accessToken 缓存、主动发送、媒体上传、待办和通讯录。

## 执行流程

1. `routes_dingtalk.handle_callback_request()` 验签。
2. `receiver.process_callback()` 解析为 `DingTalkIncomingMessage`。
3. 保存消息和会话，按 `msg_id` 去重。
4. 群聊非 @、非文本、空文本短路；richText 图文消息会先抽取文字，只有图片没有文字时提示补充指令。
5. 确认命令优先处理。
6. 普通消息进入 `AgentOrchestrator`。
7. 回复动作由 `DingTalkActionExecutor` 执行。

## 关键代码路径

- `app/api/routes_robot.py`
- `app/api/routes_dingtalk.py`
- `app/dingtalk/receiver.py`
- `app/dingtalk/models.py`
- `app/dingtalk/signature.py`
- `app/dingtalk/token.py`
- `app/dingtalk/sender.py`
- `app/dingtalk/actions.py`
- `app/dingtalk/media.py`
- `app/dingtalk/message_files.py`
- `app/dingtalk/todo.py`
- `app/dingtalk/contact.py`

## 后端 API

- `POST /robot/chat`
- `POST /chat`
- `POST /dingtalk/callback`
- `GET /dingtalk/auth/todo/{target_user_id}`
- `POST /dingtalk/auth/todo/exchange`
- `GET /dingtalk/auth/work-detail/{source_id}`
- `GET /dingtalk/todo/work-detail/{source_id}`

## 数据模型

- `messages`
- `sessions`
- `dingtalk_user_authorizations`
- `dingtalk_auth_states`

## 权限与安全规则

- 生产环境保持签名校验开启。
- `sessionWebhook` 存储和日志必须脱敏。
- 主动群发使用 `openConversationId`。
- accessToken 内存缓存，过期前刷新。
- richText 图片下载凭证、下载地址和 accessToken 不得进入普通日志、审计摘要或用户回复；工具上下文通过 `dingtalk_attachments` / `message_attachments` 传递附件元数据。
- 单元测试不得真实调用钉钉公网 API。

## 测试路径

- `tests/test_signature.py`
- `tests/test_dingtalk_message.py`
- `tests/test_callback_flow.py`
- `tests/test_dingtalk_sender_payloads.py`
- `tests/test_dingtalk_actions.py`
- `tests/test_dingtalk_auth_routes.py`
- `tests/test_dingtalk_work_todo_routes.py`
- `tests/test_dingtalk_personal_todo.py`
- `tests/test_token_cache.py`

## 维护注意事项

- 新增钉钉动作必须通过 `DingTalkActionExecutor` 或 `DingTalkSender`。
- 不要在业务模块散落 `httpx.post` 调钉钉 API。
- 修改回调 payload 时同步测试签名、消息解析、去重和回调流程。
- `DingTalkMessageFileDownloader` 使用应用 accessToken 和 `robot/messageFiles/download` 获取图片下载地址，再下载二进制内容；测试中应使用 fake downloader 或 mock HTTP。

## 已知限制

- 群聊工作流支持 text 和带文字的 richText；纯图片 richText 不进入 Agent。
- Stream 模式未实现。
- 个人待办授权页属于历史兼容入口。

## 待确认问题

- 生产环境 sessionWebhook 和用户授权 token 的加密存储策略。
