ConfirmationManager 要求：
1. 识别文本：
   - 确认 <task_no>
   - 取消 <task_no>
2. pending task 存 DB。
3. 确认人必须是原 senderStaffId 或 admin。
4. task 过期时间默认 10 分钟。
5. 确认后重新经过 PolicyGuard，但跳过 confirmation gate。
6. 执行结果回复当前 session 或私聊，按原计划执行。
7. 取消后更新 task 状态 CANCELLED。
8. 第一版如果不使用 LangGraph interrupt，也必须在 README 中写明：当前 human-in-the-loop 是通过 DB pending task + 用户确认文本实现，后续可替换为 LangGraph interrupt。

DingTalkSender / DingTalkActionExecutor 要求：
1. DingTalkTokenClient
   - get_access_token()
   - 缓存 accessToken
   - 过期前 DINGTALK_ACCESS_TOKEN_REFRESH_SKEW_SECONDS 秒刷新
   - token 请求失败抛 DingTalkApiError
2. send_by_session_webhook(session_webhook, message)
   - 支持 text、markdown
   - 支持 at_user_ids
3. send_private_message(user_id, message)
   - 调用 /v1.0/robot/oToMessages/batchSend
   - msgParam 必须是 JSON 字符串
4. send_group_message(open_conversation_id, message)
   - 调用 /v1.0/robot/groupMessages/send
   - 如果没有 openConversationId，返回明确错误
5. upload_media(file_path)
   - 调用 `POST https://oapi.dingtalk.com/media/upload`，通过 query 传入 `access_token`
   - 请求体使用 multipart/form-data，普通字段 `type=file`，文件字段 `media=<本地文件>`
   - 上传后读取返回中的 `media_id` 或 `mediaId`
   - 不要调用 `https://api.dingtalk.com/v1.0/robot/media/upload`；该地址不适用于当前企业内部应用机器人文件发送链路
   - 该部分要封装，便于根据实际钉钉媒体上传参数调整，并通过 mock 验证请求地址、query 和 multipart 字段
6. send_file_to_user / send_file_to_group
   - 先 upload_media
   - 再发送 sampleFile
   - sampleFile 的 msgParam 使用上传得到的 mediaId，同时包含 fileName、fileType
   - 本地文件必须位于 `WORKSPACE_DIR` 内，并通过文件扩展名白名单与 `MAX_UPLOAD_FILE_MB` 限制；默认上传上限为 `100MB`
   - `send_file_to_group` 必须使用 `openConversationId`，映射缺失时返回明确错误，不得把回调中的普通 `conversationId` 当作 `openConversationId`
7. 安装包下载链接交付动作
   - 适用于 `send_middleware_installer_package` 和 `send_parameterized_platform_installer_package`
   - 不走 upload_media、sampleFile、zip 中转、分卷或 `SEND_FILE_TO_GROUP`
   - `send_middleware_installer_package` 从 `INSTALLER_BUILD_WORKING_DIR/Output` 选择最新安装包
   - `send_parameterized_platform_installer_package` 从 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output` 选择最新安装包，默认对应 `E:\code\example-parameterized-platform\SwParaPlatform2\installer\Output`
   - 参数化平台 git 日志来自 `PARAMETERIZED_PLATFORM_BUILD_GIT_REPO_DIR`，默认对应 `E:\code\example-parameterized-platform`
   - 两类工具都注册为本服务托管下载文件，并生成 `PUBLIC_BASE_URL/downloads/{file_id}` 下载页
   - 同一安装包版本重复注册时沿用同一 URL；下载页显示安装包名称、打包时间、下载次数和下载按钮
   - 下载托管白名单根目录包括 `INSTALLER_BUILD_WORKING_DIR/Output` 和 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`，注册和下载时都必须做路径越界校验
   - Markdown 文本优先包含基于最新安装包打包时间往前 7 天到打包时间之间 git 日志的改动简介和下载链接；`git log` 读取失败或超时时仍必须发送下载链接，并用可读 fallback 说明 git 日志暂不可用；LLM 摘要失败时允许使用提交标题 fallback
   - 工具配置 `allow_any_group=true`，允许任意群触发；如果存在 `openConversationId` 映射，动作可使用 `GROUP_PUSH` 发送 Markdown 到群；如果没有映射，动作应使用当前 `sessionWebhook` 的 `SESSION_REPLY` 回复当前会话
8. 钉钉 API 错误要映射成可读错误：
   - token invalid
   - robot.oto.notExist
   - send.too.fast
   - invalid msgKey
   - session expired
   - media upload failed
   - group file send failed
   - 钉钉返回 HTTP 200 但业务 errcode/code 非成功时，也必须按失败处理
   - 文件发送失败时记录脱敏后的错误码、错误消息和 requestId，并优先通过当前 sessionWebhook 给用户反馈失败原因摘要，避免用户在群聊里看到沉默
   - 安装包下载链接创建失败时应返回可读失败摘要，并记录脱敏后的文件路径和错误码
9. 不要在日志中打印完整 accessToken、appSecret、sessionWebhook。
10. send_actions_node 必须只调用 DingTalkActionExecutor，不直接发 httpx 请求。
