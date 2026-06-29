Ollama 约束：
1. 本地 Ollama 默认地址：
   http://127.0.0.1:11434
2. 默认 primary model:
   deepseek-r1:14b
3. 默认 fallback model:
   deepseek-r1:32b
4. LLMClient 要支持：
   - base_url
   - model
   - fallback_model
   - timeout_seconds
   - temperature
   - structured output schema
5. 第一版使用“结构化计划输出”，不要让 Ollama tool calling 自动执行工具。
6. 调用 Ollama /api/chat：
   - stream=false
   - 优先使用 format=PlanResponse.model_json_schema()
   - 如果模型/版本不支持 format schema，降级为 prompt 强约束 JSON 输出
7. DeepSeek R1 可能输出 <think>...</think> 或非纯 JSON。LLMClient 必须实现：
   - strip_thinking_tags()
   - extract_json_object()
   - parse structured JSON
   - 如果解析失败，使用同一模型做一次 repair_json 调用
   - 最多修复 1 次，仍失败则返回 LLM_PARSE_ERROR，不执行工具
8. 闲聊回复工具和技能介绍工具使用本地 Ollama 小模型：
   - 配置项为 `OLLAMA_CHAT_MODEL`，默认可使用 `qwen3:1.7b` 或同等级轻量模型
   - `small_talk_chat` 只做自然语言闲聊回复，不使用 structured output schema
   - `introduce_robot_skills` 只根据当前可暴露给 Planner 的 `available_tools` 摘要生成简短中文能力介绍，但生成介绍前必须过滤掉 `small_talk_chat`，不向用户暴露或介绍闲聊工具；不得读取完整配置、命令模板、secret、token、webhook 或内部路径
   - 调用 `LLMChatClient.chat()` 时 `format_schema=None`，避免把闲聊回复强制解析为 Plan
   - 闲聊和技能介绍 system prompt 必须声明“不要执行工具、不要声称已调用工具、不要输出敏感信息”
   - 小模型调用失败时返回安全降级文案，不应导致整个回调流程抛出堆栈
9. 所有 LLM 输出只能作为建议，不能绕过 PolicyGuard。即使是闲聊或技能介绍，也必须通过 `ToolRegistry` 注册的低风险 Python 工具执行，并先经过 `PolicyGuard` 校验和审计。
