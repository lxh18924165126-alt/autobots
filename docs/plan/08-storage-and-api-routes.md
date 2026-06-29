数据库要求：
使用 SQLAlchemy 2.x，默认 SQLite。启动时自动 create_all，后续可迁移。
表：
1. messages
   - id
   - msg_id unique
   - conversation_id
   - conversation_type
   - conversation_title
   - sender_staff_id
   - sender_nick
   - msgtype
   - text_content
   - raw_payload_json
   - created_at
2. sessions
   - id
   - conversation_id
   - conversation_type
   - sender_staff_id
   - session_webhook_redacted
   - session_webhook_encrypted_or_raw_dev
   - session_webhook_expired_time
   - updated_at
3. tasks
   - id
   - task_no unique
   - msg_id
   - conversation_id
   - sender_staff_id
   - status
   - intent
   - tool_name
   - tool_args_json
   - risk_level
   - need_confirmation
   - result_json
   - error_message
   - created_at
   - updated_at
4. audit_logs
   - id
   - task_no
   - sender_staff_id
   - conversation_id
   - action
   - tool_name
   - input_summary_json
   - output_summary_json
   - success
   - created_at
5. download_files
   - id
   - file_id unique
   - file_name
   - file_path
   - file_size
   - packaged_at
   - source_mtime_ns
   - download_count
   - created_at
   - updated_at
   用于本服务托管中间件平台和参数化平台安装包下载页；同一安装包版本重复注册时按稳定 `file_id` 更新同一记录，下载时递增 `download_count`。

API 路由要求：
1. GET /health
返回：
{
  "ok": true,
  "service": "dingtalk-local-llm-agent-bot",
  "version": "...",
  "port": 16498,
  "agent_framework": "langgraph"
}

2. GET /ready
检查：
- 数据库是否可连接
- LangGraph 是否可构建
- Ollama 是否可连接，调用 /api/tags 或轻量请求
- 配置是否完整，至少检查 DingTalk app_key/app_secret/robot_code 是否存在；dev 环境可 warning
- 如果 `DINGTALK_ACTION_DRY_RUN=true`，钉钉发送配置缺失只能作为 warning；如果关闭 dry-run 进入 live 模式，必须具备 app_key、app_secret、robot_code 才能装配 `DingTalkSender`
返回详细 JSON，不要泄露 secret。

3. POST /dingtalk/callback
流程：
- 读取 timestamp/sign
- 如果开启验签，校验签名
- 解析回调为 DingTalkIncomingMessage
- msgId 去重；重复消息直接 200
- 保存 message
- 更新 session 信息
- 如果是群聊且未 @ 机器人，直接 200，不进入 LangGraph
- 如果是群聊且 @ 机器人，或是机器人单聊文本消息，进入 AgentOrchestrator
- 如果 msgtype 非 text，调用 action executor 用 sessionWebhook 回复“不支持该消息类型”
- 如果 text 内容为空，回复“请提供指令内容”
- 如果是确认/取消指令，可以直接交给 ConfirmationManager，也可以进入 LangGraph confirmation_node，但必须逻辑清晰
- 其他文本消息必须进入 AgentOrchestrator.invoke，也就是进入 LangGraph workflow
- HTTP 入口应尽快返回；第一版可以同步执行，但代码结构要允许后续切成后台任务
- 所有异常返回 200 给钉钉，同时记录错误，尽量通过 sessionWebhook 反馈友好错误，避免钉钉重复推送风暴

4. GET /robot
最小钉钉机器人交互 demo 探针入口。
- 返回 `ok`、服务名和 `receive_path=/robot/chat`，用于确认代理前缀能访问到服务

5. POST /robot/chat
最小钉钉机器人交互 demo 回调入口。
- 必须复用钉钉入站消息解析、签名/调试保护、`msgId` 去重、会话更新、群聊 @ 过滤和 AgentOrchestrator 入口边界
- 群聊只处理 @ 机器人的文本消息；私聊文本消息不需要 @ 即可进入 Agent
- 群内回复优先使用当前 `sessionWebhook` 执行 `SESSION_REPLY`；不要把回调中的 `conversationId` 当作 `openConversationId`
- `GET /robot/chat` 仅作为钉钉后台或代理连通性探针返回基本状态；真实消息仍必须通过 `POST /robot/chat`，不能在 GET 中执行 Agent 或工具

6. POST /chat
反向代理剥离 `/robot` 前缀时的兼容入口。
- 外部钉钉后台仍填写 `/robot/chat`；应用内 `/chat` 只用于兼容当前 nginx/frp 转发形态
- 处理逻辑必须与 `/robot/chat` 完全复用，不能另写业务分支
- dry-run 模式下不得访问钉钉公网 API；live 模式必须使用配置中的 app_key、app_secret、robot_code 装配发送器
- `GET /chat` 与 `GET /robot/chat` 一样仅作为代理剥前缀后的连通性探针

7. GET /downloads/{file_id}
本服务文件托管下载页。
- 仅用于已注册的中间件平台或参数化平台安装包
- 读取 `download_files` 记录，并校验文件仍位于 `INSTALLER_BUILD_WORKING_DIR/Output` 或 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`
- 页面显示安装包名称、打包时间、下载次数和下载按钮
- 记录不存在、文件缺失或路径越界时返回 404，不泄露服务器绝对路径

8. GET /downloads/{file_id}/file
实际安装包下载入口。
- 下载前再次校验文件仍位于 `INSTALLER_BUILD_WORKING_DIR/Output` 或 `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR/Output`
- 每次成功进入下载入口时递增 `download_count`
- `Content-Disposition` 文件名使用安装包原始文件名

9. GET /contacts/users
外部人员名单只读接口。
- 默认由 `CONTACTS_API_ENABLED=false` 关闭；未启用时不应暴露人员数据。
- 调用方必须携带 `Authorization: Bearer <CONTACTS_API_TOKEN>`；缺失或错误 token 返回未授权错误，不能复用 `X-Debug-Token`。
- 成功响应格式：
  {
    "total": 2,
    "users": [
      {"name": "张三", "userId": "0123456789"},
      {"name": "李四", "userId": "9876543210"}
    ]
  }
- `users` 中只允许包含 `name` 和 `userId`，不得返回手机号、邮箱、unionId、accessToken、AppSecret、完整钉钉错误体或其他敏感字段。
- 后端通过企业内部应用凭据获取并缓存企业 access token，递归部门和分页读取部门用户基础信息；日志只记录数量、耗时、状态和脱敏错误摘要。
- 钉钉应用必须已开通通讯录部门列表和部门用户基础信息相关权限，并配置通讯录可见范围；权限不足时返回安全错误摘要。

10. POST /debug/plan
仅 dev 且 SECURITY_ALLOW_DEBUG_ROUTES=true 启用。
Header:
X-Debug-Token: DEBUG_TOKEN
Body:
{
  "message": "...",
  "sender_staff_id": "...",
  "conversation_id": "..."
}
返回 LLM plan 和 policy decision。
不能执行真实工具。

11. POST /debug/langgraph
仅 dev 且 SECURITY_ALLOW_DEBUG_ROUTES=true 启用。
Header:
X-Debug-Token: DEBUG_TOKEN
Body:
{
  "message": "查一下系统状态",
  "sender_staff_id": "example_userid",
  "conversation_id": "example_conversation_id",
  "conversation_type": "2",
  "is_in_at_list": true
}
必须构造 DingTalkIncomingMessage，然后调用 AgentOrchestrator.invoke，返回最终 AgentState 的可安全 JSON 版本。

12. POST /debug/run-tool
仅 dev 启用，需要 X-Debug-Token。
用于本地调试工具执行，必须经过 PolicyGuard。

