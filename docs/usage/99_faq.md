# 常见问题

## 安装问题

**问：为什么 `python -m pytest` 报没有 pytest？**

当前本机系统默认 `python` 是 3.13，而项目目标是 Python 3.10。优先使用 `py -3.10` 创建环境，并使用 `.venv\Scripts\python.exe -m pytest`。

**问：依赖安装失败怎么办？**

确认虚拟环境已激活、Python 是 3.10，并重新执行 `pip install -r requirements.txt`。

## 启动问题

**问：服务默认端口是多少？**

默认端口是 `16498`。`run_dev.ps1` 固定该端口；`run_service.ps1` 和 Windows Service 安装脚本会读取 `.env` 中的 `PORT`。

**问：`/ready` 显示 Ollama 不可用怎么办？**

确认 `OLLAMA_BASE_URL`、模型名和本机 Ollama 服务状态。Ollama 冒烟脚本是 `python scripts/smoke_test_ollama.py`。

**问：Windows Service 安装失败？**

使用管理员 PowerShell，确认 `.venv` 已存在并已安装依赖，再运行 `scripts/install_windows_service.ps1 install`。

## 权限问题

**问：群聊中机器人不处理消息？**

群聊必须 @ 机器人；如果开启群白名单，群还必须在 `config/groups.yaml` 中启用。

**问：工具被拒绝？**

检查工具是否启用、用户是否允许、群是否允许、参数是否符合 schema、风险等级是否需要确认。

**问：调试接口返回 401？**

请求头必须带 `X-Debug-Token`，且值等于 `.env` 中的 `DEBUG_TOKEN`。

## 数据库与配置问题

**问：数据库在哪里？**

默认 SQLite 路径是 `data/bot.db`，由 `DATABASE_URL` 控制。

**问：如何初始化数据库？**

运行 `python scripts/init_db.py`。

**问：有没有数据库迁移？**

未发现 Alembic 或迁移目录；当前使用 SQLAlchemy `create_all()` 初始化表。

## 构建与部署问题

**问：有没有 CI？**

未发现 GitHub Actions 或其他 CI workflow。当前主要依赖本地 pytest、ruff 和 Windows Service 脚本。

**问：参数化平台构建为什么需要管理员权限？**

Release 构建可能触发 COM 注册和系统级写入。普通机器人服务不建议默认管理员运行，启用该自动化前应明确部署模式。

## 常见运行错误

- `invalid_signature`：检查钉钉回调签名、时间戳和 AppSecret。
- `GROUP_NOT_ALLOWED`：群未加入白名单。
- `TOOL_DISABLED`：工具未启用。
- `TOOL_ARGS_INVALID`：工具参数不符合 schema。
- `DINGTALK_TOKEN_GETTER_MISSING`：真实钉钉发送缺少 app key/secret 或 token 获取器。

## 日志查看方式

- 开发运行直接查看控制台。
- `run_service.ps1` 会写入 `logs/service-*.log`。
- Windows Service 安装脚本配置的服务日志也写入 `logs/`。
- 不要在日志中输出 accessToken、sessionWebhook、AppSecret、HMAC secret 或完整激活码。

