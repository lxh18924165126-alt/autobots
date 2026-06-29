# 快速开始

## 项目用途

本项目提供一个钉钉企业内部应用机器人后台服务。用户在钉钉群聊 @ 机器人或在机器人私聊发送文本指令后，服务会解析消息、调用本地 LLM 生成结构化计划、经过 `PolicyGuard` 校验，再执行已注册工具并回复钉钉。

## 最小运行流程

1. 准备 Windows + Python 3.10 环境。
2. 安装依赖并创建 `.env`。
3. 初始化 SQLite 数据库。
4. 启动 FastAPI 服务。
5. 打开 `/health` 和 `/ready` 验证服务。
6. 在钉钉开发者后台配置 HTTP 回调地址，公网路径通常指向 `/robot/chat`。
7. 在钉钉群聊 @ 机器人发送文本指令。

## 首次使用步骤

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python scripts/init_db.py
uvicorn app.main:app --host 0.0.0.0 --port 16498
```

开发调试也可以运行：

```powershell
.\run_dev.ps1
```

`run_dev.ps1` 当前固定使用 `16498` 端口并开启 `--reload`，不会读取 `.env` 中的 `PORT`。

## 登录、账号与权限

- 普通钉钉聊天入口不要求本仓库提供 Web 登录。
- 机器人会根据钉钉回调中的发送人、会话和群信息做权限判断。
- 群白名单、用户允许工具、风险等级和二次确认由 `config/groups.yaml`、`config/policy.yaml`、`config/tools.yaml` 控制。
- 调试接口需要 `X-Debug-Token`，并且必须开启 `SECURITY_ALLOW_DEBUG_ROUTES`。
- 联系人接口需要 `CONTACTS_API_ENABLED=true` 和 `Authorization: Bearer <CONTACTS_API_TOKEN>`。

## 常见入口

- 健康检查：`GET /health`
- 就绪检查：`GET /ready`
- 钉钉机器人回调：`POST /robot/chat`
- 代理兼容回调：`POST /chat`
- 钉钉应用回调：`POST /dingtalk/callback`
- 下载页：`GET /downloads/{file_id}`
- 调试 LangGraph：`POST /debug/langgraph`

## 待确认能力

- 真实钉钉消息发送需要关闭 `DINGTALK_ACTION_DRY_RUN` 并配置真实应用凭据。
- 真实 Ollama 模型是否可用取决于部署机服务状态。
- 激活码与 PMGO 依赖外部系统地址和 HMAC 配置。

