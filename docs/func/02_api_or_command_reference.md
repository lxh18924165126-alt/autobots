# API 与脚本参考

## HTTP API

| 分组 | 方法与路径 | 鉴权/开关 | 说明 | 代码路径 |
| --- | --- | --- | --- | --- |
| 健康检查 | `GET /health` | 无 | 返回服务名、版本、端口和 Agent 框架 | `app/api/routes_health.py` |
| 就绪检查 | `GET /ready` | 无 | 检查 SQLite、LangGraph、Ollama 和关键配置布尔值 | `app/api/routes_health.py` |
| 机器人探针 | `GET /robot`、`GET /robot/chat`、`GET /chat` | 无 | 连通性探针，真实消息必须 POST | `app/api/routes_robot.py` |
| 机器人回调 | `POST /robot/chat`、`POST /chat` | 钉钉签名配置 | 兼容钉钉后台和代理路径 | `app/api/routes_robot.py` |
| 钉钉回调 | `POST /dingtalk/callback` | `timestamp`、`sign` | 验签后进入 `process_callback()` | `app/api/routes_dingtalk.py` |
| 调试状态 | `GET /debug/status` | `X-Debug-Token` | 当前占位 | `app/api/routes_debug.py` |
| 调试计划 | `POST /debug/plan` | `X-Debug-Token` | 当前占位，不执行工具 | `app/api/routes_debug.py` |
| 调试 LangGraph | `POST /debug/langgraph` | `X-Debug-Token` | 构造消息并调用真实编排器 | `app/api/routes_debug.py` |
| 调试工具 | `POST /debug/run-tool` | `X-Debug-Token` | 当前占位，不执行工具 | `app/api/routes_debug.py` |
| 下载页 | `GET /downloads/{file_id}` | 无 | 返回 HTML 下载页 | `app/api/routes_downloads.py` |
| 下载文件 | `GET /downloads/{file_id}/file` | 无 | 返回文件并递增下载次数 | `app/api/routes_downloads.py` |
| 联系人 | `GET /contacts/users` | Bearer token | 返回企业用户基础名单 | `app/api/routes_contacts.py` |
| 激活码回调 | `POST /activation-code/approval-result` | HMAC | 接收外部审批结果 | `app/api/routes_activation_code.py` |
| PMGO 任务分配通知 | `POST /pmgo/notifications/task-assignment` | Bearer token | 接收 PMGO 任务分配并逐个私聊通知接收人 | `app/api/routes_pmgo.py` |
| 个人待办授权页 | `GET /dingtalk/auth/todo/{target_user_id}` | 目标用户白名单 | 历史授权页 | `app/api/routes_dingtalk_auth.py` |
| 授权交换 | `POST /dingtalk/auth/todo/exchange` | state 与目标用户校验 | 保存授权结果 | `app/api/routes_dingtalk_auth.py` |
| 工作待办详情 | `GET /dingtalk/auth/work-detail/{source_id}` | 无 | 当前工作待办详情页 | `app/api/routes_dingtalk_todo.py` |
| 兼容待办详情 | `GET /dingtalk/todo/work-detail/{source_id}` | 无 | 兼容详情页 | `app/api/routes_dingtalk_todo.py` |

## 鉴权与错误处理

- 钉钉回调签名失败返回 403。
- 回调处理异常被捕获为 HTTP 200，内容为 `ok=false` 和错误摘要。
- 调试接口关闭返回 404，token 错误返回 401。
- 联系人接口未启用返回 404，token 错误返回 401，钉钉凭据缺失返回 503。
- 激活码回调 HMAC 失败返回 401，nonce 重放返回 409，JSON 错误返回 400。
- PMGO 任务分配通知 token 错误返回 401，payload 校验失败返回 422，单个接收人发送失败不阻断其他接收人。
- `BotError` 全局转换为 400 JSON。

## 脚本与命令

| 命令 | 用途 |
| --- | --- |
| `python scripts/init_db.py` | 初始化 SQLite 表和运行目录 |
| `python scripts/smoke_test_langgraph.py` | 用 mock planner 验证 LangGraph、PolicyGuard、工具和动作 dry-run |
| `python scripts/smoke_test_ollama.py` | 检查 Ollama tags 和 chat |
| `python scripts/sample_dingtalk_callback.py` | 向本地服务发送模拟钉钉回调 |
| `.\run_dev.ps1` | 开发启动，固定 16498 和 reload |
| `.\run_service.ps1` | 手动服务模式，读取 `.env` 端口并写日志 |
| `powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install` | 安装 Windows Service |
| `powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install -SkipDependencyInstall` | 安装或刷新 Windows Service，但跳过依赖安装 |
| `powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1` | 重新安装/刷新并重启 `DingTalkLocalLLMAgentBot`，随后检查服务状态和 `/health` |
| `powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -DryRun -SkipDependencyInstall` | 预览重打包重启动作，不修改服务 |

`repackage_and_restart_windows_service.ps1` 支持 `-DryRun`、`-SkipAdminCheck`、`-SkipHealthCheck`、`-SkipDependencyInstall`、`-HealthUrl` 和 `-HealthTimeoutSeconds`。`-DryRun` 不要求管理员权限；真实执行应在管理员 PowerShell 中运行；`-SkipDependencyInstall` 会透传给 `install_windows_service.ps1 install`。

## 不适用项

本项目不是 CLI 工具、SDK 或独立前端项目。命令入口主要是部署和验证脚本，用户主入口是钉钉聊天和 HTTP 回调。
