# 代码结构

## 核心入口文件

- `app/main.py`：创建 FastAPI 应用，注册路由，启动和停止安装包后台 runner。
- `app/api/routes_robot.py`：`/robot/chat` 和 `/chat` 兼容入口。
- `app/api/routes_dingtalk.py`：钉钉回调验签和统一处理入口。
- `app/dingtalk/receiver.py`：解析、去重、保存消息并进入 orchestrator。
- `app/agent/orchestrator.py`：组装核心依赖并调用 LangGraph。
- `app/agent/graph.py`：StateGraph 节点和条件边。

## 实际目录说明

- `app/api/`：只处理 HTTP 入参、鉴权、响应和依赖注入。
- `app/core/`：配置、日志、错误、脱敏、时间工具和常量。
- `app/dingtalk/`：钉钉回调模型、签名、发送、token、媒体、待办、通讯录和用户授权。
- `app/llm/`：Ollama client、Planner、Prompt、Plan schema、JSON 修复、git 摘要。
- `app/agent/`：编排状态、节点、图、确认任务、checkpoint。
- `app/policy/`：策略模型、加载器和 `PolicyGuard`。
- `app/tools/`：工具定义、注册、执行器和各业务工具。
- `app/storage/`：数据库初始化、ORM 模型和 repository。
- `app/workers/`：后台定时构建任务。
- `app/activation/`：激活码跨系统 HMAC、client、extractor、service。
- `app/pmgo/`：PMGO client、extractor、service。
- `app/downloads/`：下载文件登记、校验、URL 构造。
- `config/`：工具、策略、群配置。
- `scripts/`：数据库初始化、冒烟检查、回调模拟、Windows Service 安装。
- `tests/`：测试文件。

## 模块边界

- 路由层不要堆业务实现。
- LLM 层只负责生成和解析 Plan。
- 策略层只负责权限、风险和参数校验结果。
- 工具层只实现工具能力，不自行决定用户是否有权执行。
- 钉钉发送集中在 `app/dingtalk/`。
- 存储层通过 repository 封装数据库访问。

## 配置文件

- `.env.example`：环境变量模板。
- `config/tools.yaml`：工具定义。
- `config/policy.yaml`：用户、群和风险策略。
- `config/groups.yaml`：群启用状态和开放会话映射。
- `pyproject.toml`：ruff 和 pytest 配置。
- `requirements.txt`：Python 依赖。

## 脚本目录

- `scripts/init_db.py`
- `scripts/smoke_test_ollama.py`
- `scripts/smoke_test_langgraph.py`
- `scripts/sample_dingtalk_callback.py`
- `scripts/install_windows_service.ps1`

## 测试目录

测试覆盖签名、消息解析、回调流程、PolicyGuard、ToolRegistry、Windows 命令、LangGraph、钉钉发送 payload、下载页、激活码、PMGO、联系人、待办和后台构建调度。

## 构建产物目录说明

- `data/`：SQLite、Windows Service 包装器等运行文件，不提交。
- `logs/`：服务日志，不提交。
- `workspace/`：工作目录，不提交。
- `/downloads/`：下载相关本地产物，不提交。
- `.venv/`：虚拟环境，不提交。

