钉钉接口约束：
1. HTTP 回调入口：
   POST /dingtalk/callback
2. 钉钉回调请求头：
   timestamp
   sign
3. HTTP 回调验签：
   - string_to_sign = timestamp + "\n" + app_secret
   - 使用 HMAC-SHA256
   - 结果 Base64
   - 使用 hmac.compare_digest 比较
   - timestamp 与当前系统时间差超过 1 小时则拒绝
   - 开发环境允许通过配置关闭验签，但生产默认必须开启
4. 钉钉回调体关键字段包括：
   - msgId
   - conversationId
   - conversationType，1 表示单聊，2 表示群聊
   - conversationTitle
   - senderStaffId
   - senderNick
   - isInAtList
   - sessionWebhook
   - sessionWebhookExpiredTime
   - msgtype
   - text.content
5. 群聊中只处理 @ 机器人的文本消息：
   - conversationType == "2"
   - isInAtList == true
   - msgtype == "text"
   如果群聊消息不是 @ 机器人，应记录日志并直接返回 200，不执行 LLM，不进入 LangGraph。
6. 第一版群聊不支持接收文件、语音、视频；如果收到非文本，回复用户“第一版群聊仅支持文本指令；如需上传文件，请私聊机器人发送。”
7. 当前会话回复优先使用 sessionWebhook。
8. 私聊用户使用接口：
   POST https://api.dingtalk.com/v1.0/robot/oToMessages/batchSend
   Header:
   x-acs-dingtalk-access-token: <accessToken>
   Content-Type: application/json
   Body:
   {
     "robotCode": "...",
     "userIds": ["senderStaffId"],
     "msgKey": "sampleText" 或 "sampleMarkdown" 或 "sampleFile",
     "msgParam": "JSON 字符串"
   }
9. 主动群发使用接口：
   POST https://api.dingtalk.com/v1.0/robot/groupMessages/send
   Header:
   x-acs-dingtalk-access-token: <accessToken>
   Content-Type: application/json
   Body:
   {
     "openConversationId": "...",
     "robotCode": "...",
     "msgKey": "...",
     "msgParam": "JSON 字符串"
   }
   注意：接收回调里的 conversationId 不要硬假设等于 openConversationId。第一版用 config/groups.yaml 维护 conversationId -> openConversationId 映射；如果找不到映射，则降级为 sessionWebhook 回复或报错。
10. 获取企业内部应用 accessToken：
    POST https://api.dingtalk.com/v1.0/oauth2/accessToken
    Body:
    {
      "appKey": "...",
      "appSecret": "..."
    }
    accessToken 需要缓存，过期前刷新。不要频繁获取。
11. 文件发送：
    - 钉钉机器人文件消息 msgKey 使用 sampleFile。
    - msgParam JSON 字符串包含 mediaId、fileName、fileType。
    - fileType 必须通过项目 allowlist 校验；demo 文件工具可发送 allowlist 内的默认测试文件，不允许从自然语言拼接任意文件路径。
    - 发送文件前需要调用媒体上传接口获取 media_id/mediaId。
    - 企业内部应用机器人文件发送使用钉钉媒体上传接口 `POST https://oapi.dingtalk.com/media/upload`，不要使用 `https://api.dingtalk.com/v1.0/robot/media/upload`。
    - 媒体上传请求通过 query 传入 `access_token`，multipart/form-data 中包含 `type=file` 和 `media=<本地文件>`；成功返回中的 `media_id` 或 `mediaId` 再写入 `sampleFile` 的 msgParam。
    - 媒体上传接口封装在 DingTalkMediaClient 中，不要散落到业务里。
    - 媒体上传或 groupMessages/send 返回钉钉业务错误时，需要记录脱敏后的错误码、错误消息和 requestId，并优先通过当前 sessionWebhook 给用户返回失败反馈，避免真实群聊里表现为沉默。
    - `send_middleware_installer_package` 和 `send_parameterized_platform_installer_package` 是例外：中间件平台与参数化平台安装包不走钉钉媒体上传、zip 中转、分卷或 `SEND_FILE_TO_GROUP`，而是发送 Markdown 改动简介和本服务 `/downloads/{file_id}` 下载页链接；没有 `openConversationId` 映射时可以使用当前 `sessionWebhook` 回复。
12. 通讯录人员名单读取：
    - 仅企业内部应用机器人在钉钉开发者后台开通通讯录接口权限并配置通讯录可见范围后，才能读取组织成员基础信息。
    - 读取全员名单时应先获取部门列表，递归子部门，再按部门分页调用部门用户基础信息接口。
    - 对外暴露的人员名单接口只能返回 `name` 和 `userId`；不得返回手机号、邮箱、unionId、企业 accessToken、AppSecret 或钉钉原始敏感响应。
    - accessToken 仍复用企业内部应用 `AppKey/AppSecret` 获取并缓存，过期前刷新；接口日志只能记录调用结果摘要、数量、耗时和脱敏错误。
    - 钉钉通讯录权限至少应覆盖部门列表和部门用户基础信息；如果后续读取手机号、邮箱等详情字段，必须单独评估权限、策略和审计，不得扩展当前 `/contacts/users` 响应字段。
