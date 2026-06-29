# 第 1 批次基础骨架说明

本文面向后续开发与验收，汇总 `docs/plan/README.md` 中第 1 批次涉及的基础约束。原始需求以 `docs/plan/` 为准，本文只做执行提示和检查清单，不替代原文。

## 批次范围

第 1 批次对应计划文档中的 `00`、`03`、`04`、`05`、`13`，重点是把项目从空仓库搭成可运行的 Windows + Python 3.10 后端骨架：

- 固定首版目标：FastAPI 后端、SQLite、Ollama、本地 LangGraph StateGraph 工作流、默认端口 `16498`。
- 首版必须引入 LangGraph，并使用显式 `StateGraph` 节点表达流程；不得使用 LangChain `create_agent` 或自动 Agent 执行器。
- LLM 只能生成结构化 Plan，所有工具、Windows 命令、HTTP 调用和钉钉动作执行都必须在独立策略校验之后发生。
- 基础批次主要建立项目结构、配置入口、运行脚本、计划与进度记录、README/AGENTS 规则和最小验收闭环。

## 架构约束

- 服务端口默认 `16498`，允许通过 `.env` 覆盖。
- 业务分层保持清晰：`api` 只做路由和依赖注入，`dingtalk` 处理钉钉协议，`llm` 封装 Ollama 和 Plan，`agent` 承载 LangGraph 编排，`policy` 负责安全校验，`tools` 负责白名单工具，`storage` 负责 SQLite 持久化。
- Ollama 访问必须通过统一 `LLMClient`，外部业务代码不得直接调用 Ollama。
- LangGraph 第一版需要显式节点，例如 `parse_message`、`plan_with_llm`、`evaluate_policy`、`handle_confirmation`、`execute_tool`、`summarize_result`、`decide_actions`、`send_actions`、`persist_audit`。
- Checkpoint 优先预留 `langgraph-checkpoint-sqlite`；如果 Windows 依赖或 API 适配阻塞，允许先用 `MemorySaver` 跑通，并在文档/TODO 中说明切换路径。
- Windows 命令只能来自白名单模板和参数 schema，必须避免用户自然语言或 LLM 原始输出直接进入 shell。
- 钉钉动作必须通过 `DingTalkActionExecutor` / `DingTalkSender` 封装，业务流程中不要散落钉钉 HTTP 请求。

## 文件职责

- 根目录文件由主 Agent 维护：`README.md`、`PLAN.md`、`PROGRESS.md`、`.env.example`、`requirements.txt`、`pyproject.toml`、`run_dev.ps1`、`run_dev.bat`。
- `docs/plan/` 是原始需求拆分索引，不应在实现批次中改写原文。
- `docs/foundation-batch-notes.md` 记录第 1 批次执行提示、验收命令、风险和后续衔接，可在批次完成或验收发现偏差时追加更新。
- `app/`、`tests/`、`config/`、`scripts/` 的实现和测试由主 Agent 或对应实现 Agent 负责；文档同步 Agent 不应写入这些目录。

## 验证命令

第 1 批次结束时，至少需要为基础骨架记录以下验证结果；不能把未执行项写成已完成：

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/init_db.py
python scripts/smoke_test_langgraph.py
python scripts/smoke_test_ollama.py
pytest
ruff check .
uvicorn app.main:app --host 0.0.0.0 --port 16498
```

启动服务后还需要验证：

```powershell
Invoke-RestMethod http://127.0.0.1:16498/health
Invoke-RestMethod http://127.0.0.1:16498/ready
python scripts/sample_dingtalk_callback.py
```

其中 Ollama 不可用时，`scripts/smoke_test_ollama.py` 应输出清晰 warning 并以 `0` 退出，避免阻塞核心骨架验收。

## 剩余风险

- 真实钉钉 AppKey、AppSecret、RobotCode、回调 Token 和群会话映射只能由用户填入 `.env` 或配置文件，不能写入源码或文档。
- 钉钉媒体上传、文件发送和主动群发需要后续联调真实钉钉环境；第 1 批次应保持 mock-friendly 封装。
- LangGraph SQLite checkpoint 依赖和 API 可能受版本影响；如降级到 `MemorySaver`，需保留抽象和后续迁移说明。
- Windows 服务命令测试只能覆盖安全模板、参数校验、危险字符拦截、超时和 `shell=False`，不得执行危险真实命令。
- `sessionWebhook` 存储与日志必须脱敏；生产环境仍需评估加密或最小化保存策略。

## 后续批次衔接

- 第 2 批次接入钉钉与配置时，应继续遵守固定端口、签名校验、群聊 @ 过滤、`msgId` 去重和 accessToken 缓存约束。
- 第 3 批次实现 LLM 与 Schema 时，应保证非法 JSON、非结构化输出或模型异常不会触发工具执行。
- 第 4 批次实现工具与 PolicyGuard 时，应覆盖允许、拒绝、二次确认三类策略结果。
- 第 5 批次完善 LangGraph 编排时，应证明模拟回调能够进入完整 workflow，并使用 `thread_id` 关联一次对话。
- 第 6 批次收尾时，应把最终验收命令、环境阻塞项和 TODO 同步记录到 `PROGRESS.md` 与相关文档。

## 2026-06-08 执行记录

主 Agent 已完成第 1 批次基础骨架：根目录计划与进度文件、依赖清单、环境变量样例、配置样例、FastAPI 入口、健康检查、核心配置、错误基类、脱敏工具、SQLite 初始化入口、启动脚本和后续批次模块占位文件。

已验证：

- `py -3.10 -m venv .venv`
- `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
- `.\.venv\Scripts\python.exe scripts/init_db.py`
- `.\.venv\Scripts\python.exe -m pytest -q`，结果为 `5 passed`
- `.\.venv\Scripts\ruff.exe check .`，结果为 `All checks passed!`
- `.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py`，结果为 `ollama smoke test ok`
- 短生命周期启动 uvicorn 后，`/health` 和 `/ready` 均返回可用状态

仍需后续批次完成：

- `scripts/smoke_test_langgraph.py` 目前只是可执行占位入口，完整 LangGraph workflow 将在第 5 批次实现。
- `/dingtalk/callback` 目前是 M2 占位路由，尚未实现签名校验、消息解析、去重和 orchestrator 入口。
