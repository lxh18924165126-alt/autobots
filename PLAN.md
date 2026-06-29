# 开发计划

本文按 `docs/plan/README.md` 的批次顺序推进实现。

## M1 项目骨架、配置、日志、错误基类

- 创建 Python 3.10 项目结构、依赖清单、`pyproject.toml`。
- 创建 `.env.example`、`config/*.yaml`、启动脚本。
- 实现配置加载、基础日志、错误基类、脱敏工具、健康检查。
- 创建 `PLAN.md`、`PROGRESS.md` 和 README 基础说明。

## M2 数据库、钉钉模型、验签、回调路由

- 实现 SQLite 表结构和仓储。
- 实现钉钉回调模型、签名校验、消息解析、`msgId` 去重。
- 实现 `/dingtalk/callback` 路由和相关测试。

## M3 Ollama LLMClient、JSON 修复、PlanResponse

- 封装 Ollama Client 和统一 LLMClient。
- 实现 PlanResponse schema、Prompt、JSON 提取与修复。
- 覆盖非法 JSON 不执行工具的回归测试。

## M4 ToolRegistry、PolicyGuard、WindowsCommandExecutor

- 实现工具注册表、系统状态工具、文件生成工具、本地 HTTP 工具。
- 实现 Windows 命令白名单模板、参数校验、`shell=False` 和超时。
- 实现 PolicyGuard 允许、拒绝、二次确认分支。

## M5 LangGraph StateGraph 工作流跑通

- 实现 AgentState、节点、条件边、checkpoint 抽象和 AgentOrchestrator。
- 使用显式 StateGraph 节点串起消息解析、计划、策略、执行、总结、动作和审计。
- 让 `scripts/smoke_test_langgraph.py` 使用 mock planner 完整跑通。

## M6 钉钉动作执行器、测试、README、smoke scripts

- 实现 DingTalkSender、媒体上传、动作执行器。
- 完成 smoke scripts、README、PROGRESS 和最终验收记录。
- 运行 `pytest`、`ruff check .`、`uvicorn`、`/health`、`/ready` 和模拟回调。
