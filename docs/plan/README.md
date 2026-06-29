# 开发需求索引目录

本目录由原始开发需求文档按连续行段拆分生成。各模块需求书正文保持原文内容不改写、不压缩、不重排；索引仅用于后续目标模式开发时定位模块、控制上下文和安排实现顺序。

## 模块需求文档

| 顺序 | 模块 | 原文行号 | 建议用途 |
| --- | --- | --- | --- |
| 01 | [项目总览与架构约束](./00-project-overview-and-architecture.md) | 1-45 | 项目目标、固定端口、Ollama/LangGraph 基础约束、安全总原则与 LangGraph 技术依据。 |
| 02 | [钉钉接入与消息发送](./01-dingtalk-integration.md) | 46-118 | HTTP 回调、验签、消息过滤、sessionWebhook、私聊、群发、accessToken 缓存与文件发送约束。 |
| 03 | [Ollama 与 LLMClient](./02-ollama-llm-client.md) | 119-145 | Ollama 默认模型、结构化计划输出、JSON 提取修复、DeepSeek R1 think 标签处理。 |
| 04 | [技术栈、依赖与项目结构](./03-tech-stack-and-project-structure.md) | 146-291 | Python/FastAPI/SQLAlchemy/LangGraph 依赖、requirements.txt 内容、项目目录结构。 |
| 05 | [目标模式与里程碑](./04-target-mode-milestones.md) | 292-320 | PLAN.md、PROGRESS.md、6 个里程碑、阶段验证命令与最终证明要求。 |
| 06 | [配置文件需求](./05-configuration-files.md) | 321-439 | .env.example、config/groups.yaml、config/policy.yaml、config/tools.yaml 示例与配置要求。 |
| 07 | [核心 Pydantic Schema](./06-core-pydantic-schemas.md) | 440-525 | DingTalkIncomingMessage、PlanResponse、ToolResult、ActionDirective、PolicyDecision、AgentState 字段要求。 |
| 08 | [LangGraph 工作流设计](./07-langgraph-workflow.md) | 526-581 | AgentGraphFactory、StateGraph、checkpointer、节点、条件边、graph.invoke 配置与测试要求。 |
| 09 | [数据库与 API 路由](./08-storage-and-api-routes.md) | 582-699 | SQLite 表结构、/health、/ready、/dingtalk/callback、debug 接口要求。 |
| 10 | [AgentOrchestrator 与 LLM Prompt](./09-orchestrator-and-prompts.md) | 700-749 | Orchestrator 状态构造、意图分支、工具执行路径、审计、Prompt 输出规则。 |
| 11 | [工具、PolicyGuard 与 Windows 命令](./10-tools-policy-and-windows-command.md) | 750-816 | ToolRegistry、WindowsCommandExecutor、内置工具、PolicyGuard 安全校验。 |
| 12 | [二次确认与钉钉动作执行](./11-confirmation-and-dingtalk-actions.md) | 817-858 | ConfirmationManager、pending task、DingTalkSender、DingTalkActionExecutor、媒体上传与错误映射。 |
| 13 | [日志、错误处理与测试覆盖](./12-logging-errors-and-tests.md) | 859-954 | 日志脱敏、BotError 体系、API 异常处理、pytest 覆盖清单。 |
| 14 | [README、AGENTS、脚本、实现优先级与验收](./13-readme-agents-scripts-and-acceptance.md) | 955-1126 | README/AGENTS/run_dev/scripts 要求、阶段优先级、编码风格、验收标准和最终输出。 |

## 建议开发批次

1. 基础骨架批次：00、03、04、05、13 中的项目结构、PLAN.md、PROGRESS.md、README/AGENTS/run_dev 基础要求。
2. 钉钉与配置批次：01、05、08 中的回调、验签、消息解析、accessToken、配置加载与健康检查。
3. LLM 与 Schema 批次：02、06、09 中的 LLMClient、PlanResponse、JSON 修复、Prompt 与 Orchestrator 输入输出契约。
4. 工具与安全批次：10、11 中的 ToolRegistry、WindowsCommandExecutor、PolicyGuard、ConfirmationManager 和钉钉动作执行器。
5. LangGraph 编排批次：07、09 中的 StateGraph 节点、条件边、checkpoint、AgentOrchestrator 完整工作流。
6. 验证收尾批次：12、13 中的测试覆盖、smoke scripts、ruff、pytest、uvicorn、/health、/ready 和最终 PROGRESS.md 记录。

## 使用方式

后续目标模式开发时，优先将本索引作为入口；每次只读取当前批次对应的模块需求书，并在完成模块后按原文要求更新验证结果和项目文档。
