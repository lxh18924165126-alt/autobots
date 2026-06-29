# 多 Agent 分析摘要

本目录保存本轮文档整理的中间角色摘要。最终入口不指向本目录，最终文档见 `docs/usage/`、`docs/func/` 和 `docs/DOCUMENTATION_INDEX.md`。

## 协作方式

- 用户要求启用 AgentHub 多 Agent 协作。
- 当前 PowerShell 环境未找到 `team` CLI，也未在 `E:\code` 下发现 `src/cli/team.py`，因此本轮使用 Codex 并行子 Agent 执行 AgentHub 角色分工。
- 各角色只读分析，不修改文件；最终文档由主线程作为 Docs Integrator 统一写入。

## Explorer Agent

- 识别项目为 Windows 部署取向的 FastAPI 后端服务，不是前后端分离项目。
- 技术栈为 Python 3.10、FastAPI、Uvicorn、Pydantic v2、SQLAlchemy 2.x、SQLite、httpx、PyYAML、psutil、LangGraph、pytest、ruff。
- 发现已有文档分散在 README、`docs/plan/`、批次说明、专题说明中，缺少当前实际能力总览、用户手册和维护手册。
- 差异点包括：`.env.example` 推荐模型与 `app/core/config.py` 默认模型不同；`run_dev.ps1` 固定端口 16498；部分历史文档已落后于当前实现。

## Code Architecture Agent

- 入口是 `app/main.py`，真实回调入口为 `/robot/chat`、`/chat` 和 `/dingtalk/callback`。
- 主链路为 `DingTalk receiver -> AgentOrchestrator -> LangGraph StateGraph -> LLM Plan -> PolicyGuard -> ToolRegistry -> DingTalkActionExecutor`。
- `PolicyGuard` 校验工具存在、启用、群权限、用户权限、参数 schema 和风险等级。
- `ToolRegistry` 从 `config/tools.yaml` 加载工具；Windows 命令走模板和 `shell=False`。
- 发现实现差异：`audit_node()` 当前只追加状态事件，未看到实际调用 `AuditLogRepository` 持久化审计。

## Backend/API Agent

- API 分组包括健康检查、机器人回调、钉钉回调、调试接口、下载页、联系人接口、激活码审批回调、钉钉授权页和工作待办详情页。
- `/debug/plan`、`/debug/run-tool` 和 `/debug/status` 当前是安全占位；`/debug/langgraph` 会真实调用编排器。
- 联系人接口需要 `CONTACTS_API_ENABLED=true` 和 Bearer token。
- 激活码审批回调使用 HMAC 头、时间窗和 nonce 防重放。

## Frontend/UI Agent

- 未发现独立前端应用、`templates/`、`static/`、React/Vue/Next 工程。
- 真实用户界面来自钉钉聊天、Markdown 消息、FastAPI 直接返回的下载页、待办授权页和工作待办详情页。
- 激活码审批页面由外部激活码系统负责，本仓库只处理工具调用、回调和钉钉通知。

## Data/Config Agent

- SQLite 是 MVP 唯一支持的数据库类型；初始化通过 `scripts/init_db.py` 调用 `Base.metadata.create_all()`。
- 表实体包括 messages、sessions、tasks、audit_logs、download_files、dingtalk 授权状态、activation 请求/nonce、PMGO 请求。
- 未发现 Alembic 或正式迁移目录；备份恢复未提供自动脚本。
- `.env`、`config/git_credentials.local.ini`、`data/`、`logs/`、`workspace/`、`downloads/` 都不应提交。

## QA/Deploy Agent

- 推荐命令：`.venv\Scripts\python.exe -m pytest`、`.venv\Scripts\python.exe -m ruff check .`。
- 系统默认 `python` 是 3.13，项目目标是 Python 3.10；本机 `py -3.10` 可用。
- pytest 和 ruff 在 `.venv` 中可用，PATH 中未直接找到 ruff。
- 未发现 CI workflow；部署主要依赖 README 和 `scripts/install_windows_service.ps1`。

