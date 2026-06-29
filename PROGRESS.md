# 开发进度

## 2026-06-08

### M1 项目骨架、配置、日志、错误基类

已完成基础骨架。

已运行命令：

- `py -3.10 -m venv .venv`
- `.\.venv\Scripts\python.exe -m pip install --upgrade pip`
- `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`
- `.\.venv\Scripts\python.exe -m pytest tests/test_core_foundation.py -q`
- `.\.venv\Scripts\python.exe -m pytest tests/test_project_structure.py -q`
- `.\.venv\Scripts\python.exe scripts/init_db.py`
- `.\.venv\Scripts\ruff.exe check . --fix`
- `.\.venv\Scripts\ruff.exe check .`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py`
- `.\.venv\Scripts\python.exe scripts/smoke_test_langgraph.py`
- 短生命周期启动 `uvicorn app.main:app --host 127.0.0.1 --port 16498` 后请求 `/health`、`/ready`

结果：

- Python 3.10 虚拟环境创建成功。
- 依赖安装成功。
- 核心配置/脱敏/错误基类/健康检查测试：`4 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 项目结构测试：`1 passed`。
- 当前全部测试：`5 passed`，存在同一个 FastAPI TestClient 依赖层弃用警告。
- SQLite 初始化成功：`data\bot.db`，并确认 `data`、`logs`、`workspace` 运行目录。
- `ruff check .`：`All checks passed!`。
- Ollama smoke：`ollama smoke test ok`。
- LangGraph smoke 入口：以 `0` 退出，并提示完整 workflow 会在 M5 实现。
- `/health` 返回 `status=ok`、`agent_framework=langgraph`、`receive_mode=http`。
- `/ready` 返回 SQLite、LangGraph、Ollama 和配置状态，未泄露 secret。

遗留问题：

- `scripts/smoke_test_langgraph.py` 当前只是 M5 前的占位入口，尚不能证明完整 LangGraph workflow。
- 后续批次尚未实现钉钉回调、LLM Plan、PolicyGuard、工具执行和完整 LangGraph workflow。

### M2 数据库、钉钉模型、验签、回调路由

数据层已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_storage_models.py -q`
- `.\.venv\Scripts\ruff.exe check app/storage tests/test_storage_models.py`

结果：

- SQLAlchemy 数据层测试：`4 passed`。
- 数据层 ruff 检查：`All checks passed!`。

已完成内容：

- `messages`、`sessions`、`tasks`、`audit_logs` 四张表的 SQLAlchemy 2.x ORM 模型。
- `init_database(settings)` 使用 `Base.metadata.create_all(engine)` 初始化 SQLite。
- `check_database(database_url)` 实际连接数据库并执行健康检查。
- `MessageRepository`、`SessionRepository`、`TaskRepository`、`AuditLogRepository` 的最小仓储方法。

遗留问题：

- M2 的钉钉签名、消息解析、回调路由和 debug 路由契约仍在进行。

钉钉签名、消息模型和健康接口契约已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_signature.py tests/test_dingtalk_message.py tests/test_health_ready_contract.py tests/test_core_foundation.py -q`
- `.\.venv\Scripts\ruff.exe check app/dingtalk app/api tests/test_signature.py tests/test_dingtalk_message.py tests/test_health_ready_contract.py tests/test_core_foundation.py`
- `.\.venv\Scripts\python.exe -m pytest -q`

结果：

- 签名/消息模型/健康契约目标测试：`12 passed`。
- 受影响范围 ruff 检查：`All checks passed!`。
- 当前全量测试：`17 passed`，存在 FastAPI TestClient 依赖层弃用警告。

已完成内容：

- 钉钉回调签名生成与校验，使用 HMAC-SHA256、Base64 和 `hmac.compare_digest`，并拒绝超过 1 小时的 timestamp。
- `DingTalkIncomingMessage` 支持钉钉字段别名解析，并区分单聊、群聊、文本消息、群聊是否 @ 机器人。
- `/health` 调整为 M2 文档要求的 `ok/service/version/port/agent_framework` 契约。

遗留问题：

- `/dingtalk/callback` 尚未接入验签、保存消息、session upsert、去重和 workflow 分支。
- `/debug/plan`、`/debug/langgraph`、`/debug/run-tool` 仍待按后续批次补齐。

钉钉回调基础流程已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_callback_flow.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- 回调流程测试：`4 passed`。
- 当前全量测试：`21 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `/dingtalk/callback` 接入配置控制的签名校验入口。
- 回调解析为 `DingTalkIncomingMessage`。
- 消息保存、session upsert、`msgId` 去重。
- 群聊未 @ 机器人时保存后直接返回，不进入 workflow。
- 空文本返回“请提供指令内容”。
- @ 文本进入 `AgentOrchestrator.invoke` 占位入口，完整 LangGraph workflow 仍在 M5 实现。

遗留问题：

- 非文本消息目前只返回友好提示，真实 sessionWebhook 发送动作将在 M6 接入。
- debug 路由仍待补齐 `/debug/plan`、`/debug/langgraph`、`/debug/run-tool` 的完整行为。

钉钉 accessToken 缓存已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_token_cache.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- accessToken 缓存测试：`2 passed`。
- 当前全量测试：`23 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `DingTalkAccessTokenClient` 封装企业内部应用 accessToken 获取。
- token 按 `expireIn` 缓存，并在过期前 `refresh_skew_seconds` 刷新。
- 单元测试使用 `httpx.MockTransport`，未调用真实钉钉公网 API。

遗留问题：

- accessToken 客户端尚未接入 `DingTalkSender`，发送动作将在 M6 实现。

debug 路由保护与 M2 接口 smoke 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_debug_routes.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`
- 短生命周期启动 `uvicorn app.main:app --host 127.0.0.1 --port 16498`，设置 `DINGTALK_VERIFY_CALLBACK_SIGNATURE=false` 后运行 `.\.venv\Scripts\python.exe scripts\sample_dingtalk_callback.py`

结果：

- debug 路由测试：`5 passed`。
- 当前全量测试：`28 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。
- 示例钉钉回调 smoke：HTTP `200`，返回 `workflow.status=not_implemented`、`milestone=M5`，证明当前请求能进入 orchestrator 占位入口。

已完成内容：

- `/debug/plan`、`/debug/langgraph`、`/debug/run-tool` 受 `SECURITY_ALLOW_DEBUG_ROUTES` 与 `X-Debug-Token` 保护。
- `/debug/plan` 明确不执行工具。
- `/debug/run-tool` 明确标记后续必须经过 PolicyGuard。
- `scripts/sample_dingtalk_callback.py` 可重复生成唯一 `msgId`，并模拟群聊 @ 机器人文本消息。

遗留问题：

- debug 路由目前是安全占位契约；真实 LLM Plan、PolicyGuard 和 LangGraph 调用将在 M3/M4/M5 逐步实现。

### M3 Ollama LLMClient、JSON 修复、PlanResponse

核心 schema 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_core_schemas.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- 核心 schema 测试：`7 passed`。
- 当前全量测试：`35 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `PlanResponse` Pydantic schema，覆盖 intent、confidence、risk、响应目标和回复格式约束。
- `GeneratedFile`、`ToolResult`、`ActionDirective` schema。
- `PolicyDecision` schema。
- `AgentState` TypedDict。
- `DingTalkIncomingMessage` 保留原始 raw payload，并限制 `conversationType` 为单聊/群聊。

遗留问题：

- LLM JSON 提取/修复、Ollama Client、LLMPlanner 和 Prompt 尚未实现。

LLM JSON 提取与 PlanResponse 解析已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_llm_json_utils.py -q`
- `.\.venv\Scripts\ruff.exe check .`
- `.\.venv\Scripts\python.exe -m pytest -q`

结果：

- LLM JSON 工具测试：`5 passed`。
- 当前全量测试：`40 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `strip_thinking_tags()` 清理 DeepSeek R1 `<think>...</think>` 输出。
- `extract_json_object()` 从前后缀、代码块等非纯 JSON 文本中提取第一个平衡 JSON 对象。
- `parse_plan_response_text()` 将 LLM 输出解析为 `PlanResponse`。
- 解析失败统一抛出 `LLM_PARSE_ERROR`，避免错误输出进入工具执行流程。

遗留问题：

- 最多一次 repair JSON 的模型调用逻辑仍待在 LLMPlanner/OllamaClient 中实现。

OllamaClient 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_ollama_client.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- OllamaClient 测试：`2 passed`。
- 当前全量测试：`42 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- 封装 Ollama `/api/chat`，固定 `stream=false`。
- 支持 `format=PlanResponse.model_json_schema()` 一类结构化 schema 参数。
- 支持 temperature 配置。
- primary model 请求失败时降级 fallback model。

遗留问题：

- LLMPlanner 的 plan/repair/summarize 仍待实现。

LLMPlanner 与 Prompt 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_llm_planner.py -q`
- `.\.venv\Scripts\ruff.exe check .`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py`

结果：

- LLMPlanner 测试：`4 passed`。
- 当前全量测试：`46 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。
- Ollama smoke：`ollama smoke test ok`。

已完成内容：

- `SYSTEM_PROMPT` 明确只输出 JSON、不能执行工具、只能选择 `available_tools`。
- `build_planning_messages()` 构造规划上下文。
- `build_repair_messages()` 构造一次 JSON 修复请求。
- `LLMPlanner.plan()` 调用 chat client，优先使用 `PlanResponse.model_json_schema()`，解析失败时最多 repair 一次。

遗留问题：

- `LLMPlanner.summarize()` 尚未实现，工具结果总结将在 M5/M6 工作流中接入。
- `/debug/plan` 当前仍是安全占位，真实 LLM plan 与 PolicyGuard 联动将在 M4/M5 后补齐。

### M4 ToolRegistry、PolicyGuard、WindowsCommandExecutor

ToolRegistry、内置工具和 WindowsCommandExecutor 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_tool_registry.py tests/test_windows_command.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- 工具注册与 Windows 命令测试：`7 passed`。
- 当前全量测试：`53 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `ToolRegistry` 从 `config/tools.yaml` 加载工具配置。
- `list_tools_for_prompt()` 不泄露 `command_template`。
- `system_status` 和 `generate_text_report` 内置 Python 工具。
- `WindowsCommandExecutor` 使用模板占位符、schema regex、危险字符拦截、`subprocess.run(..., shell=False)` 和输出长度限制。
- disabled 工具禁止执行。

遗留问题：

- PolicyGuard 与 ConfirmationManager 尚未实现。
- Windows 命令输出仅做长度限制，后续可补充更细粒度文本脱敏策略。

PolicyGuard 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_policy_guard.py -q`
- `.\.venv\Scripts\ruff.exe check .`
- `.\.venv\Scripts\python.exe -m pytest -q`

结果：

- PolicyGuard 测试：`6 passed`。
- 当前全量测试：`59 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- 工具不存在、禁用工具拒绝。
- 群白名单、群启用状态和群工具权限校验。
- 用户授权和 allowed_tools 校验。
- L4 直接拒绝，L3 或 `requires_confirmation=true` 进入二次确认。
- 工具参数先经 `ToolRegistry.validate_args()` 清洗后写入 `PolicyDecision.sanitized_tool_args`。

遗留问题：

- 文件发送路径和扩展名策略将在文件发送/钉钉动作批次补齐。
- ConfirmationManager 尚未实现。

ConfirmationManager 已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_confirmation.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- ConfirmationManager 测试：`6 passed`。
- 当前全量测试：`65 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- 识别 `确认 <task_no>` 与 `取消 <task_no>`。
- 创建 DB pending task，默认 10 分钟过期。
- 原 senderStaffId 或 admin 可确认。
- 过期任务拒绝并更新状态。
- 取消任务更新为 `CANCELLED`。
- 确认任务更新为 `CONFIRMED`，并返回 `skip_confirmation_gate=True` 供后续重新经过 PolicyGuard 时跳过确认门。

遗留问题：

- 确认后的工具执行链路将在 M5 LangGraph 编排中接入。

### M5 LangGraph StateGraph 工作流跑通

路由 helper 与 Orchestrator 初始状态已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_langgraph_routing.py tests/test_langgraph_state.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- LangGraph 路由/状态测试：`5 passed`。
- 当前全量测试：`70 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `route_after_plan()`、`route_after_policy()`、`route_after_confirmation()` 条件分支 helper。
- `AgentOrchestrator.build_thread_id()`，群聊使用 `conversationId:senderStaffId`，单聊使用 `senderStaffId`，缺失用户时使用 `anonymous`。
- `AgentOrchestrator.build_initial_state()`，包含消息、用户、会话、thread_id、文本、prompt 工具摘要和空执行状态。

遗留问题：

- LangGraph `StateGraph` 节点和完整 invoke 流程尚未接入。

LangGraph StateGraph 完整编排已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_langgraph_orchestrator.py tests/test_langgraph_routing.py tests/test_langgraph_state.py -q`
- `.\.venv\Scripts\python.exe scripts/smoke_test_langgraph.py`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- LangGraph orchestrator/路由/状态测试：`9 passed`。
- LangGraph smoke：`langgraph smoke test ok`，返回 `thread_id=example_conversation_id:example_userid`、`final_reply=系统状态查询完成`、`action=SESSION_REPLY`。
- 当前全量测试：`74 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `AgentGraphFactory` 使用 `StateGraph`、`START`、`END` 组装显式节点。
- 支持 `MemorySaver` checkpointer；SQLite checkpoint 预留并在不兼容时 fallback 到 memory。
- 实现 `load_context_node`、`plan_node`、`policy_node`、`confirmation_node`、`execute_tool_node`、`summarize_node`、`decide_actions_node`、`send_actions_node`、`audit_node`、`error_node`。
- `AgentOrchestrator.invoke()` 使用 `graph.invoke(..., config={"configurable": {"thread_id": thread_id}})`。
- `send_actions_node` 只调用 `DingTalkActionExecutor` dry-run，不直接访问钉钉公网 API。
- `scripts/smoke_test_langgraph.py` 使用 mock planner，不依赖真实 Ollama。

遗留问题：

- `DingTalkActionExecutor` 目前是 dry-run，真实 sessionWebhook、私聊、群发、文件发送将在 M6 实现。
- audit_node 当前记录内存事件，完整审计落库可在 M6 收尾中扩展。

### M6 钉钉动作执行器、测试、README、smoke scripts

DingTalkSender payload 封装已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_dingtalk_sender_payloads.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- 钉钉 sender payload 测试：`4 passed`。
- 当前全量测试：`78 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `send_by_session_webhook()` 支持 text、markdown 和 at_user_ids payload。
- `send_private_message()` 封装 `/v1.0/robot/oToMessages/batchSend`。
- `send_group_message()` 封装 `/v1.0/robot/groupMessages/send`。
- `msgParam` 统一使用 JSON 字符串。
- 文件消息使用 `sampleFile`，包含 mediaId、fileName、fileType。

遗留问题：

- 媒体上传和 `DingTalkActionExecutor` 真实动作执行仍待实现。

DingTalkActionExecutor 与媒体上传封装已完成。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_dingtalk_actions.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- 钉钉动作执行测试：`5 passed`。
- 当前全量测试：`83 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `DingTalkActionExecutor` 支持 dry-run，测试模式不访问公网。
- 非 dry-run 时统一调用 `DingTalkSender`，节点不直接发 HTTP。
- 支持 session 回复、私聊、群发、用户文件和群文件动作。
- 文件发送前通过 `DingTalkMediaClient.upload_media()` 获取 media_id。
- 文件动作限制在 `WORKSPACE_DIR` 下，文件类型限制为 xlsx、pdf、zip、rar、doc、docx。

遗留问题：

- 媒体上传 URL 和参数仍需结合真实钉钉环境联调确认。

ready 检查与 token 失败测试已补强。

已运行命令：

- `.\.venv\Scripts\python.exe -m pytest tests/test_health_ready_contract.py tests/test_token_cache.py -q`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`

结果：

- health/ready 与 token 缓存测试：`5 passed`。
- 当前全量测试：`84 passed`，存在 FastAPI TestClient 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。

已完成内容：

- `/ready` 对 Ollama `/api/tags` 做短超时连接检查，并保留安全配置状态。
- accessToken 获取 HTTP 失败会抛出 `DINGTALK_TOKEN_HTTP_ERROR`，测试不访问真实公网。

### 最终验收与收尾文档

已按 `docs/plan/README.md` 的顺序完成 6 个建议开发批次，并按“实现一步功能，提交推送一次代码到 Gitee”的要求逐步提交推送。

已运行命令：

- `.\.venv\Scripts\python.exe scripts/init_db.py`
- `.\.venv\Scripts\python.exe -m pytest -q`
- `.\.venv\Scripts\ruff.exe check .`
- `.\.venv\Scripts\python.exe scripts/smoke_test_ollama.py`
- `.\.venv\Scripts\python.exe scripts/smoke_test_langgraph.py`
- 短生命周期启动 `uvicorn app.main:app --host 127.0.0.1 --port 16498`，设置 `DINGTALK_VERIFY_CALLBACK_SIGNATURE=false` 后请求 `/health`、`/ready`，并运行 `.\.venv\Scripts\python.exe scripts\sample_dingtalk_callback.py`

结果：

- SQLite 初始化成功：`data\bot.db`，并确认 `data`、`logs`、`workspace` 运行目录。
- 全量 pytest：`84 passed`，存在 FastAPI TestClient / Starlette 依赖层弃用警告。
- 全量 ruff：`All checks passed!`。
- Ollama smoke：`ollama smoke test ok`。
- LangGraph smoke：`langgraph smoke test ok`，返回 `thread_id=example_conversation_id:example_userid`、`final_reply=系统状态查询完成`、`action=SESSION_REPLY`。
- `/health` 返回 HTTP `200`，包含 `ok=true`、`service=dingtalk-local-llm-agent-bot`、`port=16498`、`agent_framework=langgraph`。
- `/ready` 返回 HTTP `200`，SQLite、LangGraph memory checkpoint、Ollama `/api/tags` 连接检查均为可用状态；钉钉真实 `app_key`、`robot_code` 未配置，未泄露 secret。
- 示例钉钉回调返回 HTTP `200`，进入完整 workflow：LLM Plan -> PolicyGuard -> `system_status` 工具执行 -> session reply dry-run -> audit events。

剩余风险：

- 未配置真实钉钉 `AppKey`、`AppSecret`、`RobotCode`、生产回调 Token、真实群会话映射和真实用户授权，因此未进行钉钉公网真实发消息、媒体上传和文件发送联调。
- 媒体上传 URL 与参数已封装隔离，仍需在真实钉钉环境中按官方接口联调确认。
