# M3 LLM 与 Schema 批次说明

本文面向 M3 LLM 与 Schema 批次的实现、验收和交接，汇总 `docs/plan/02-ollama-llm-client.md`、`docs/plan/06-core-pydantic-schemas.md`、`docs/plan/09-orchestrator-and-prompts.md` 中的关键要求。原始需求以 `docs/plan/` 为准，本文只做执行提示和检查清单，不替代原文。

## 批次范围

M3 对应计划索引中的“LLM 与 Schema 批次”，主要覆盖 Ollama 客户端、结构化 Plan 输出、核心 Pydantic schema、Planner 行为、JSON 修复和 Prompt 契约：

- 统一通过 `LLMClient` 访问本地 Ollama，默认地址 `http://127.0.0.1:11434`，默认主模型 `deepseek-r1:14b`，默认 fallback 模型 `deepseek-r1:32b`。
- 第一版使用结构化计划输出，LLM 只能提出 `PlanResponse` 建议，不能执行工具、Windows 命令、HTTP 请求、钉钉发送动作或文件操作。
- Ollama `/api/chat` 默认 `stream=false`，优先使用 `format=PlanResponse.model_json_schema()`；模型或版本不支持 schema format 时，降级为 Prompt 强约束 JSON 输出。
- DeepSeek R1 可能输出 `<think>...</think>` 或非纯 JSON，必须在客户端侧清理、提取、解析和有限修复，解析失败不得进入工具执行。
- `AgentOrchestrator` 后续应以 `DingTalkIncomingMessage` 构造 `AgentState`，由 `LLMPlanner.plan(context)` 生成计划，再进入策略校验、工具执行、总结和动作发送分支。

## Schema 契约

M3 的核心 schema 是 LLM、Agent 编排、工具结果、策略判断和钉钉动作之间的稳定边界。字段名、枚举值和语义应保持一致，避免各层以临时 dict 互相猜测：

- `DingTalkIncomingMessage` 表示钉钉入站消息，必须包含 `msg_id`、`conversation_id`、`conversation_type`、发送人、@ 状态、`session_webhook`、消息类型、文本内容和 `raw` 原始摘要。
- `PlanResponse` 是 LLM 唯一允许输出的规划结果，必须包含 `intent`、`confidence`、用户消息摘要、工具名、工具参数、风险等级、确认需求、回复目标、回复格式、回复文本和 `reasoning_summary`。
- `reasoning_summary` 只能是简短可展示摘要，不能保存或暴露模型完整推理过程。
- `ToolResult` 表示工具执行后的安全结果，包含是否成功、工具名、用户可读消息、结构化数据、生成文件、建议动作和错误码。
- `ActionDirective` 表示待执行的钉钉动作，动作类型限定为当前会话回复、私聊、群发、给用户或群发送文件、无动作；文件路径和目标 ID 必须由后续策略与动作层再次校验。
- `PolicyDecision` 表示策略结果，包含是否允许、原因、是否需要确认、拒绝码和已清洗工具参数。
- `AgentState` 必须定义在 `app/agent/state.py`，至少承载入站消息、用户与会话信息、工具列表、Plan、策略结果、工具结果、动作、最终回复、错误、任务号、确认状态和审计事件。

## LLMClient 与 Planner 行为

- `LLMClient` 应支持 `base_url`、`model`、`fallback_model`、`timeout_seconds`、`temperature` 和 structured output schema 配置。
- `LLMPlanner.plan(context)` 负责把用户文本、会话信息和 `available_tools` 转为 `PlanResponse`，不得在 Planner 内执行工具或直接调用钉钉 API。
- `available_tools` 只能暴露工具名、描述、参数 schema、风险等级等必要摘要，不应泄露 Windows 命令模板、密钥、内部 URL 或敏感配置。
- 当 `confidence < 0.6` 时，Planner/编排层应把消息归类为 `small_talk_chat` 闲聊工具，而不是直接澄清或静默；回复可在闲聊工具中自然表达不确定或追问。
- 当 `intent == "chat"`、`ask_clarification` 或 `no_action`，或者没有明确业务工具可选时，应规范化为 `intent="run_tool"`、`tool_name="small_talk_chat"`，继续经过工具存在性检查、`PolicyGuard.evaluate()`、ToolExecutor 和审计。
- 当 `intent == "reject"` 或命中安全拒绝场景时，不得归入闲聊工具，也不得执行任何工具，应直接生成安全拒绝动作并审计。
- 当 `intent == "run_tool"` 时，必须先确认 `tool_name` 存在，再调用 `PolicyGuard.evaluate()`；只有策略允许且不需要二次确认时，才可调用 ToolExecutor。
- 工具结果总结可以交给 `LLMPlanner.summarize()` 或本地 summarizer，但总结只能基于 `ToolResult`，不能编造工具执行结果。

## JSON 修复安全边界

JSON 清理和修复只服务于把模型输出转为 schema 合法的 `PlanResponse`，不能扩大 LLM 权限：

- 先执行 `strip_thinking_tags()`，移除 `<think>...</think>` 内容，避免保存或展示模型完整推理。
- 再执行 `extract_json_object()`，只提取一个 JSON 对象；不要接受 Markdown 包裹、解释文本或多个候选对象作为最终结果。
- 解析时必须使用 Pydantic schema 校验字段完整性、枚举值、类型和 `confidence` 范围。
- 如果解析失败，可以使用同一模型做一次 `repair_json` 调用，最多修复 1 次。
- 修复仍失败时返回 `LLM_PARSE_ERROR`，不得调用工具、不得发送高风险动作，用户侧只返回可读错误或澄清提示。
- JSON 修复不得补造工具执行结果、不得放宽工具名白名单、不得把自然语言命令转为 Windows shell 命令。
- 所有 LLM 输出都只是建议，最终执行必须经过 `PolicyGuard` 和工具层参数校验。

## Prompt 要点

`app/llm/prompts.py` 中的 system prompt 应明确以下约束：

- 角色是企业内部钉钉机器人的意图规划器。
- 只能输出符合 schema 的 JSON，不输出 Markdown 包裹、解释文本或额外字段。
- 不能执行工具，不能编造工具执行结果。
- 只能从 `available_tools` 中选择工具。
- 涉及 Windows 命令、服务重启、配置修改、删除文件、发送文件、群发消息、私聊敏感信息等操作时，提高 `risk_level` 并设置 `need_confirmation=true`。
- 指令不清楚、置信度低、只是普通闲聊或没有明确业务工具时，优先输出 `intent=run_tool`、`tool_name=small_talk_chat`；兼容旧模型输出的 `chat`、`ask_clarification` 或 `no_action` 应由编排层规范化到该工具。
- 请求任意 shell、删除系统文件、绕过权限、查看密钥或读取敏感配置时输出 `intent=reject`、`risk_level=L4`。
- 默认回复目标：普通查询使用 `current_session`，用户要求私聊时使用 `private`，用户要求发群里时使用 `group`，敏感结果优先 `private`。
- 所有输出字段必须完整，`reasoning_summary` 只能写简短可展示摘要。

## Orchestrator 衔接

M3 产出的 schema 与 Planner 应为后续编排提供稳定输入输出：

- `AgentOrchestrator` 接收 `DingTalkIncomingMessage` 后构造初始 `AgentState`，包含用户、会话、文本、线程 ID 和经过 ToolRegistry + PolicyLoader 过滤后的工具列表。
- LangGraph `plan_node` 只调用 `LLMPlanner.plan(context)`，不得执行工具。
- 普通聊天、澄清类、低置信度和无明确业务工具分支应规范化为 `small_talk_chat` 工具计划，并经过 `ToolRegistry`、`PolicyGuard`、ToolExecutor 和审计。
- 安全拒绝分支应直接生成安全拒绝动作并审计，不执行工具。
- 工具分支必须经过工具存在性检查、`PolicyGuard.evaluate()`、二次确认判断和 ToolExecutor。
- 根据 `plan.response_target` 与 `tool_result.suggested_actions` 决定钉钉动作，但动作执行仍由 `DingTalkActionExecutor` / `DingTalkSender` 统一封装。
- 所有步骤需要写审计日志；工具执行失败时只返回用户可读错误，不暴露堆栈或敏感配置。

## 验证命令

M3 完成后建议至少记录以下实际命令结果；不可把未执行项写成已通过：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py
```

如果 M3 改动触及 Orchestrator 或 LangGraph 入口，还需要补充：

```powershell
.\.venv\Scripts\python.exe scripts/sample_dingtalk_callback.py
```

针对性测试应至少覆盖：

- `PlanResponse`、`ToolResult`、`ActionDirective`、`PolicyDecision` 和 `AgentState` 的必填字段、枚举值和非法输入校验。
- `<think>...</think>` 清理、JSON 对象提取、schema format 输出、Prompt-only JSON 降级、一次 repair 成功和 repair 失败。
- repair 失败返回 `LLM_PARSE_ERROR` 且不会调用 ToolExecutor。
- `confidence < 0.6`、`chat`、`ask_clarification`、`no_action` 规范化为 `small_talk_chat` 后进入工具链；`reject` 直接拒绝且不会调用 ToolExecutor；业务 `run_tool` 覆盖允许、策略拒绝和需要确认分支。
- Prompt 工具列表摘要不泄露 command template、secret、token、完整 webhook 或敏感配置。

## 剩余风险

- 本地 Ollama 服务、DeepSeek R1 模型可用性和模型版本差异会影响 schema format 支持，需要在验收记录中区分服务不可达、模型未拉取和 schema format 不兼容。
- JSON 修复只能提升容错，不能保证模型意图正确；高风险行为仍依赖 `PolicyGuard`、工具参数 schema 和二次确认。
- `reasoning_summary` 的长度和内容需要测试约束，防止模型把完整推理或敏感上下文写入可展示摘要。
- `available_tools` 摘要需要和后续 ToolRegistry 保持一致，避免 Planner 看到已禁用工具或看不到必要参数 schema。
- Planner 总结工具结果时存在幻觉风险，必须用 `ToolResult` 约束输入，并通过测试覆盖不能编造文件、命令输出或钉钉发送状态。
- M3 只建立 LLM 与 schema 契约，真实钉钉动作、Windows 命令和文件发送仍需后续批次通过 mock 与策略测试验证。

## 2026-06-08 文档同步记录

本文由 M3 文档同步 worker 根据三份计划文档新增，未修改 `docs/plan/` 原文，未修改 `app/`、`tests/`、`config/`、`scripts/`、`README`、`PLAN`、`PROGRESS` 或 `AGENTS`。后续主 Agent 完成 M3 实现和验证后，可在本节追加实际修改文件、验证命令输出和未完成项。
