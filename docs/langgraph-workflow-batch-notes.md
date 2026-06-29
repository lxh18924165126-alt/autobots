# M5 LangGraph 编排批次说明

本文面向 M5 LangGraph workflow 与 AgentOrchestrator 批次的实现、验收和交接，汇总 `docs/plan/07-langgraph-workflow.md`、`docs/plan/09-orchestrator-and-prompts.md` 中的关键要求。原始需求以 `docs/plan/` 为准，本文只做批次说明和检查清单，不替代原文。

## 批次范围

M5 主要把前序批次中的钉钉入站消息、LLM Plan、PolicyGuard、ToolExecutor 和钉钉动作封装串成显式 LangGraph 流程：

- 在 `app/agent/graph.py` 中实现 `AgentGraphFactory`，使用 `StateGraph`、`START`、`END` 构建编排图。
- `AgentOrchestrator` 接收 `DingTalkIncomingMessage`，构造初始 `AgentState`，再通过 compiled graph 执行完整流程。
- LangGraph 节点只负责流程编排，不直接散落钉钉 HTTP 请求、Windows 命令或工具执行细节。
- LLM 仍只能生成结构化 Plan；工具执行必须先经过 `PolicyGuard`，钉钉动作必须通过 `DingTalkActionExecutor`。
- 工具定义可以声明 `response_target` / `response_format`，工具执行后的动作决策应使用工具配置作为默认回复目标和格式。
- 测试模式或缺少真实 `sessionWebhook` 时，发送动作必须 dry-run，不访问钉钉公网 API。

## LangGraph 节点

M5 编排图至少应定义以下节点，并保持职责单一：

- `load_context_node`：从入站消息和配置构造上下文，填充用户、会话、文本、`thread_id`、可用工具摘要等状态。
- `plan_node`：只调用 `LLMPlanner.plan(context)` 生成 `PlanResponse`，不得执行工具或发送钉钉消息。
- `policy_node`：仅在 `intent == "run_tool"` 时调用 `PolicyGuard.evaluate()`，产出允许、拒绝或需要确认的策略结果；普通闲聊、低置信度、`ask_clarification`、`no_action` 和没有明确业务工具的消息应先规范化为 `run_tool + small_talk_chat` 后进入本节点。
- `confirmation_node`：处理二次确认状态，创建或读取 pending task，并生成确认、取消或继续执行所需的状态。
- `execute_tool_node`：是唯一允许调用 `ToolExecutor` 的图节点，执行前必须检查 `policy_decision.allowed`。
- `summarize_node`：把 `ToolResult` 转为用户可读 Markdown 回复，可调用 `LLMPlanner.summarize()` 或本地 summarizer，但不能编造工具结果。
- `decide_actions_node`：根据 Plan、策略结果、工具结果、ToolDefinition 回复目标/格式和建议动作生成 `ActionDirective` 列表。
- `send_actions_node`：调用 `DingTalkActionExecutor` 执行动作；测试模式或缺少真实会话 webhook 时必须 dry-run。
- `audit_node`：统一写入消息、计划、策略、工具、动作和错误审计摘要，日志与持久化内容必须脱敏。
- `error_node`：处理 Plan 解析失败、工具不存在、节点异常等错误，生成可读回复并进入审计。

## 意图路由兜底

编排层可以在 Planner 输出之后、`PolicyGuard` 执行之前做确定性意图兜底，用于修正模型对高价值业务工具的明显误判。当前必须覆盖的兜底场景包括激活码申请和 PMGO 任务创建。

激活码申请：

- 当用户原文明确表达申请“激活码”“授权码”或“注册码”，例如“来个参数化激活码”时，应强制路由到 `apply_activation_code`。
- 该兜底可以覆盖 Planner 误选的 `send_parameterized_platform_installer_package` 或 `send_middleware_installer_package`，避免用户要激活码却收到安装包。
- “激活码申请流程是什么”“怎么申请授权码”等流程咨询、说明查询或知识问答不属于真实申请，不应触发 `apply_activation_code`，也不应改路由到安装包工具。
- 兜底只负责修正工具名和必要的计划字段，不得绕过 `ToolRegistry`、`PolicyGuard`、二次确认、审计或工具参数校验。

PMGO 任务创建：

- 当用户原文明确表达创建、记录、登记、新增或提交任务/需求/问题/缺陷/工作项时，应强制路由到 `create_pmgo_task`。
- 该兜底可以覆盖 Planner 误选的 `send_demo_group_file`、`send_middleware_installer_package` 或 `send_parameterized_platform_installer_package`，避免真实建单诉求被误处理成 demo 文件或安装包发送。
- 流程咨询、任务查询、项目状态查询、闲聊、没有创建动词的泛泛描述和低置信创建意图不属于真实建单，不应触发 `create_pmgo_task`。
- 项目低置信度追问续答是已开始的 PMGO 建单流程，不是新的用户意图；只有当同一 `conversation_id + sender_staff_id` 命中未过期 `WAITING_PROJECT` 状态，且本轮消息只是项目名、项目简称或项目线索补充时，编排层才应跳过重新调用 Planner 做意图识别，直接用原始建单上下文和本轮补充项目名构造 `run_tool + create_pmgo_task` 计划，防止续答被误路由到安装包或文件发送工具。
- 若用户在存在未过期 `WAITING_PROJECT` 时又发送完整的新建单请求，例如“中间件增加一条需求，支持排队机制”，或发送其他明确业务意图、查询、咨询、申请、文件发送等请求，不应被旧追问状态吞掉，也不应直接使用未知项目落单；应按普通新消息进入 Planner 和 PMGO 兜底判断，项目仍低置信时继续追问。
- 兜底必须发生在 `policy_node` 前，且只修正工具名和必要计划字段；后续仍必须经过 `ToolRegistry`、`PolicyGuard`、参数校验、审计和动作发送边界。

## 条件边

M5 必须用条件边显式表达主流程分支：

- `START -> load_context_node -> plan_node`；若 `plan_node` 发现同一 `conversation_id + sender_staff_id` 存在未过期 PMGO `WAITING_PROJECT` 状态，且本轮消息只是项目名、项目简称或项目线索补充，则本轮消息作为项目追问续答直接构造 `create_pmgo_task` 计划并进入后续策略分支，不再把补充项目名交给 Planner 重新识别意图。完整新建单请求、其他明确业务意图、过期状态或不匹配状态必须按普通新消息处理。
- `plan_node` 后：`chat`、`ask_clarification`、`no_action`、低置信度或没有明确业务工具的计划先规范化为 `run_tool + small_talk_chat`，再进入 `policy_node`；业务工具 `run_tool` 直接进入 `policy_node`；`reject` 进入 `decide_actions_node` 并不得执行工具；Plan 解析失败进入 `error_node`。
- `policy_node` 后：`denied` 进入 `decide_actions_node`；`require_confirmation` 进入 `confirmation_node`；`allowed` 进入 `execute_tool_node`。
- `confirmation_node` 后：`pending` 进入 `send_actions_node`；`confirmed` 进入 `execute_tool_node`；`cancelled` 进入 `send_actions_node`。
- `execute_tool_node -> summarize_node -> decide_actions_node -> send_actions_node -> audit_node -> END`。
- `error_node -> audit_node -> END`。

这些条件边需要通过 `tests/test_langgraph_routing.py` 覆盖，重点验证低置信度、普通聊天、拒绝、工具允许、工具拒绝、需要确认、确认后执行、取消和解析失败等路径。

## Orchestrator 与 thread_id

`AgentOrchestrator` 是钉钉回调和 LangGraph 的入口边界，应提供：

- `invoke(message: DingTalkIncomingMessage) -> AgentState`。
- `ainvoke(message: DingTalkIncomingMessage) -> AgentState`，如当前实现支持异步流程。
- `build_thread_id(message) -> str`。

构造初始 `AgentState` 时应至少包含：

- `user_id = senderStaffId`。
- `conversation_id`、`conversation_type`、`conversation_title`。
- `text_content`。
- `thread_id`。
- 经过 `ToolRegistry` 与 `PolicyLoader` 过滤后的 `available_tools`。

调用 compiled graph 时必须传入 LangGraph config，确保 checkpoint 与会话线程关联：

```python
graph.invoke(
    initial_state,
    config={"configurable": {"thread_id": thread_id}},
)
```

`thread_id` 建议稳定关联一次钉钉会话或确认任务上下文，避免钉钉重试、二次确认和后续总结丢失上下文。`msgId` 去重仍应由回调或存储层保障，不能只依赖 LangGraph checkpoint。

## Dry-run Action 边界

`send_actions_node` 的 dry-run 行为是 M5 与真实钉钉发送之间的安全边界：

- `DINGTALK_ACTION_DRY_RUN=true` 时必须 dry-run；关闭该配置进入 live 模式后，才允许使用 appKey、appSecret、robotCode 装配的 `DingTalkSender` 发送。
- 测试模式、调试模式、缺少真实 `sessionWebhook`、`sessionWebhookExpiredTime` 已过期或动作目标不足时，不访问钉钉公网 API。
- dry-run 应返回可审计的动作摘要，例如动作类型、目标类型、是否会发送文件、用户可读消息摘要和跳过原因。
- dry-run 不应输出完整 `sessionWebhook`、`accessToken`、AppSecret、文件内容或敏感配置。
- 真实发送仍必须委托 `DingTalkActionExecutor` / `DingTalkSender`，不要在节点里直接 `httpx.post`。
- 文件发送、主动群发、私聊敏感信息和高风险动作即使在 dry-run 中也应保留策略与确认状态，避免测试路径掩盖生产风险。

## 验证命令

M5 完成或回归时建议记录以下实际命令结果；未执行项不得写成已通过：

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_langgraph_routing.py tests/test_langgraph_orchestrator.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_callback_flow.py
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
```

如果本批次修改了 LLM Plan、Prompt、总结或模型调用边界，还需要补充：

```powershell
.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py
```

如果本批次修改了钉钉回调入口或 orchestrator 接入，还需要补充：

```powershell
.\.venv\Scripts\python.exe scripts/sample_dingtalk_callback.py
```

当前模拟脚本使用 ASCII 文本 `@robot run system_status` 作为验收输入，避免控制台编码影响，并校验回调能够进入 LLM Plan、PolicyGuard、`system_status` 工具执行、session reply dry-run 和审计事件。

最小机器人 demo 需要补充验证：`test_private_reply` 工具执行后生成 `PRIVATE_REPLY`；`test_group_reply` 工具执行后生成当前群聊 `SESSION_REPLY`，并优先使用 `sessionWebhook`，不得把 `conversationId` 当作 `openConversationId`。

针对性测试应至少覆盖：

- `graph.invoke` 调用时传入 `configurable.thread_id`。
- `plan_node` 解析失败进入 `error_node`，且不会执行工具。
- `confidence < 0.6` 规范化为 `small_talk_chat`，并经过 `policy_node` 和允许后的 `execute_tool_node`。
- `intent == "chat"`、`ask_clarification`、`no_action` 和没有明确业务工具的计划规范化为 `small_talk_chat`，不直接生成回复或静默。
- `intent == "reject"` 不进入 `policy_node` 或 `execute_tool_node`，直接生成安全拒绝动作并审计。
- `intent == "run_tool"` 时工具不存在、策略拒绝、需要确认和允许执行的完整分支。
- 激活码申请兜底：Planner 误选 `send_parameterized_platform_installer_package` 或 `send_middleware_installer_package` 时，若用户原文明确申请“激活码/授权码/注册码”，进入 `policy_node` 前应改为 `apply_activation_code`；流程咨询负例不得触发真实申请工具。
- PMGO 任务创建兜底：Planner 误选 `send_demo_group_file`、`send_middleware_installer_package` 或 `send_parameterized_platform_installer_package` 时，若用户原文明确创建/新增/记录任务、需求、问题、缺陷或工作项，进入 `policy_node` 前应改为 `create_pmgo_task`；流程咨询、查询和低置信负例不得触发真实建单工具。
- PMGO 项目追问续答：同一 `conversation_id + sender_staff_id` 存在未过期 `WAITING_PROJECT` 时，下一条仅补充项目名、项目简称或项目线索的消息应跳过 Planner 意图识别，直接构造 `create_pmgo_task` 计划并继续经过 `policy_node`、工具执行、动作发送和审计；完整新建单请求、其他明确业务意图、过期或不匹配的状态应按普通新消息处理，低置信项目仍应继续追问。
- `execute_tool_node` 在 `policy_decision.allowed` 不为真时拒绝调用 ToolExecutor。
- `send_actions_node` 在测试模式或缺少真实 webhook 时 dry-run，并通过 mock 验证没有调用钉钉公网 API。
- `DINGTALK_ACTION_DRY_RUN=false` 的 live 模式通过 mock 验证 `DingTalkSender` 使用配置中的 appKey、appSecret、robotCode 和缓存 token 装配请求；测试仍不得真实调用钉钉公网 API。
- 所有成功、拒绝、确认、错误路径最终进入 `audit_node`。

## 剩余风险

- LangGraph SQLite checkpointer 依赖和 API 可能随版本变化；如果 M5 暂时 fallback 到 `MemorySaver`，需要保留清晰 TODO 和后续迁移路径。
- 二次确认等待期间权限、工具配置或群策略可能变化，确认后必须重新走 `PolicyGuard`，避免执行过期授权。
- `thread_id` 生成策略需要兼顾群聊、单聊、钉钉重试和 pending task；过粗会串会话，过细会丢上下文。
- dry-run 只能证明不会真实发送钉钉请求，不能替代 M6 对真实 `DingTalkSender` payload、accessToken 缓存、媒体上传和 API 错误映射的 mock 验证。
- 工具结果总结存在模型幻觉风险，必须约束总结只基于 `ToolResult`，并通过测试避免编造命令输出、文件路径或发送结果。
- 审计日志需要覆盖节点级状态变化，但不能保存完整 webhook、token、密钥、敏感文件内容或模型完整推理。

## 2026-06-08 文档同步记录

本文由 M5 文档同步 worker 根据两份计划文档新增，未修改 `docs/plan/` 原文，未修改 `app/`、`tests/`、`config/`、`scripts/`、`README`、`PLAN`、`PROGRESS` 或 `AGENTS`。当前工作区存在未跟踪的 `tests/test_langgraph_routing.py` 与 `tests/test_langgraph_state.py`，本文档未读取或修改这些文件；后续主 Agent 完成 M5 实现和验证后，可在本节追加实际修改文件、验证命令输出和未完成项。

## 2026-06-09 文档同步记录

本文补充 ToolDefinition `response_target` / `response_format` 对动作决策的影响、demo 工具 `test_private_reply` / `test_group_reply` 的期望动作、`DINGTALK_ACTION_DRY_RUN` 与 live 模式发送边界，以及群聊回复优先 `SESSION_REPLY` + `sessionWebhook` 的验收要求。未修改 `app/`、`tests/`、`config/`、`scripts/` 或 `README`。

## 2026-06-17 文档同步记录

本文补充 PMGO 任务创建在 `PolicyGuard` 前的确定性路由纠偏：明确创建/新增/记录任务、需求、问题、缺陷或工作项时，Planner 对 demo 文件工具或安装包工具的误选应改为 `create_pmgo_task`；负例仍不得触发真实建单。同时记录 PMGO `WAITING_PROJECT` 项目追问续答契约：同一会话和用户的未过期追问状态只应吞掉项目名、项目简称或项目线索补充，直接续接 `create_pmgo_task`，但不得绕过策略、工具执行、动作发送或审计；完整新建单请求、其他明确业务意图、过期或不匹配状态必须按普通新消息处理，低置信项目继续追问。未修改 `docs/plan/` 原文，未修改 `app/`、`tests/`、`config/`、`scripts/` 或 `README`。
