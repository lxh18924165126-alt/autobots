# 钉钉本地 LLM Agent 机器人 Agent 工作规则

## 基本约定
- 永远使用简体中文回复用户。
- 本文件是项目级 Harness 入口，只放关键规则和文档索引；需要细节时按需读取相关源码、`README.md` 和 `docs/`。
- 允许智能体在遵守本文件和用户指令的前提下使用已启用的 Superpowers 插件/技能；Superpowers 用于补强工作方法，不得绕过本项目安全、分层、验证和文档规则。
- 不要把大段通用知识、外部文章或视频转录内容塞进本文件，避免上下文噪声淹没项目规则。

## 项目背景
- 项目名称：钉钉本地 LLM Agent 机器人（首版 MVP）。
- 项目目标：构建一个部署在 Windows 服务器上的钉钉企业内部应用机器人后台服务，通过钉钉群聊 @ 或机器人单聊接收指令，调用本地 Ollama LLM 分析用户意图，经过独立安全策略校验后调用白名单工具、本地服务、Windows 命令或钉钉动作执行器，并返回群内回复、私聊消息、文件或 Markdown 结果。
- 主要用户：需要在钉钉中通过自然语言安全调用本地 AI、内部服务、Windows 运维能力、文件生成与消息推送能力的内部业务、实施与运维人员。
- 当前形态：后端 FastAPI + SQLite + Ollama 本地模型服务 + 自研轻量 Agent 编排层；首版以钉钉 HTTP 回调模式为主，服务默认运行在 Windows/Python 3.10 环境的 `16498` 端口。

## 文档索引与查阅规则
- 总索引：`docs/DOCUMENTATION_INDEX.md`，按普通用户、管理员、部署、后端开发、测试、运维和接手维护者组织阅读路径。
- 使用说明：`docs/usage/README.md`，面向普通使用者、管理员和部署人员，包含快速开始、安装启动、配置、模块使用和 FAQ。
- 功能/技术说明：`docs/func/README.md`，面向开发、维护和测试人员，包含系统总览、代码结构、API/脚本、数据模型、模块维护、测试验证和维护指南。
- 需求与历史计划：`docs/plan/README.md`，保存首版 MVP 的需求拆分和历史计划；使用时需结合 `docs/func/` 里的当前实现说明判断是否过期。
- 项目 README：`README.md`，保留项目概览、启动方式和重要专题入口；更细内容优先查 `docs/DOCUMENTATION_INDEX.md`。
- 专题文档：`docs/activation-code-approval-flow.md`、`docs/dingtalk-personal-todo-auth.md`、`docs/windows-service-deployment.md` 和各批次说明按需查阅。
- 运行时不要把 `AGENTS.md` 当详细架构文档；需要技术栈、目录、API、数据模型、配置、测试或部署细节时，先查上述索引和对应文档，再读取源码。

## Harness 工作流
- 开始任务前先按需调用 `superpowers:using-superpowers` 识别适用技能，再用 `rg`、`sed`、`git status` 等方式定位上下文，确认相关模块和已有改动。
- 本项目开发任务默认使用 `agenthub-collaboration` 技能作为协作流程入口：先判断任务属于单 Agent、轻量多 Agent、完整生命周期还是 AgentHub 托管。
- 需求澄清、行为设计、复杂计划、功能开发、缺陷排查、验证收尾和代码评审可以优先使用 Superpowers 中的对应技能（如 `brainstorming`、`writing-plans`、`test-driven-development`、`systematic-debugging`、`verification-before-completion`、`requesting-code-review`），但必须按任务风险控制深度，避免为小改动引入不必要流程。
- 小范围明确修改可以直接实施；涉及架构、数据迁移、跨核心模块协议、钉钉 API 契约、Ollama 调用、PolicyGuard、Windows 命令、安全策略、文件发送或部署配置改动时，先给出简短方案、影响面和验证方式。
- 把大需求拆成可验证的小步骤，每一步只改与当前目标直接相关的文件。
- 遇到不确定的第三方 API、框架行为、平台限制或外部协议时，先查源码、现有文档或最新官方资料，不凭印象硬写。
- 不要为了完成当前需求重写无关模块、替换技术栈、绕过已有服务层或删除用户已有改动。
- 修改完成后必须给出实际验证结果；不能只说“已完成”。
- 涉及功能修改时，主 Agent 完成功能实现和自测后，必须启动一个文档同步子 Agent 检查并更新 `docs/` 中对应说明；最终由主 Agent 汇总代码、配置、测试和文档一致性。

## AgentHub 协作规则
- 使用 `agenthub-collaboration` 技能不等于每个任务都启动 AgentHub 或多 Agent；小范围、低风险改动可以按单 Agent 流程直接完成并自检。
- Superpowers 可以作为 AgentHub 之外的单 Agent 或轻量协作流程增强：例如用 `dispatching-parallel-agents`、`subagent-driven-development` 辅助拆分独立任务，用 `executing-plans` 跟踪已确认计划；是否启动 Codex 子 Agent 或 AgentHub 托管仍以本节规则和用户确认要求为准。
- 当涉及功能改动时，必须启动一个 Codex 子 Agent 同步检查并更新 `docs/` 目录中的项目说明文档；主 Agent 负责代码实现和最终集成，文档子 Agent 负责文档同步建议或改动。
- 中等风险或上下文不清的任务，按 Explorer -> Builder -> Tester 的轻量流程处理，必要时使用 Codex 子 Agent，并保持文件职责不重叠。
- 遇到跨越多种功能模块的改动（例如同时影响钉钉回调、LLM Plan、PolicyGuard、工具注册、Windows 命令、钉钉动作执行、配置、文档或测试中的多个区域）时，必须先主动询问用户是否启用多 Agent 模式；除功能改动时必需的 `docs/` 文档同步子 Agent 外，只有用户明确同意后，才启动其他 Codex 子 Agent 或 AgentHub 托管流程。
- 跨模块功能、架构改动、迁移、复杂缺陷、长期任务或用户明确要求 AgentHub 时，按 Explorer -> PM -> Builder -> Tester -> Reporter 生命周期处理。
- 选择 AgentHub 托管时，遵循 `team analyze`、`team design`、用户确认、`team run`、`team board/status/trace` 的闭环；多 Agent 可能写同一文件前必须使用文件锁或指定单一集成人。
- 多 Agent 或 AgentHub 任务必须明确角色、任务边界、文件所有权、验收标准和最终汇总方式。

## 架构护栏
- 后端保持分层：`api` 负责路由和请求响应，`dingtalk` 负责钉钉协议与动作封装，`llm` 负责模型调用和结构化输出，`agent` 负责流程编排，`policy` 负责安全校验，`tools` 负责工具注册与执行，`storage` 负责数据持久化。
- LLM 只能输出结构化 Plan，不能直接执行工具、Windows 命令、HTTP 调用、钉钉发送动作或文件操作。
- 所有工具执行前必须经过 `PolicyGuard`；禁止在路由、LLM 层、工具层或调试接口中绕过 `PolicyGuard`。
- Windows 命令只能来自白名单模板，必须使用参数化占位符和 `shell=False`；禁止把用户自然语言或 LLM 原始输出拼接成 shell 命令。
- 钉钉动作必须通过 `DingTalkActionExecutor` / `DingTalkSender` 统一发送；不要在业务流程中散落 `httpx.post` 调钉钉 API。
- HTTP 回调模式必须校验钉钉 `timestamp` 和 `sign`；生产环境禁止关闭签名校验。
- 钉钉 `accessToken` 必须缓存并在过期前刷新；禁止频繁请求 token，禁止在日志或响应中暴露 token。
- 群聊场景只处理 @ 机器人的文本消息；非 @ 群消息应记录后直接返回，不进入 LLM 和工具执行。
- 群聊首版不支持接收文件、语音、视频；用户需要上传文件时，应引导其私聊机器人。
- `msgId` 必须用于消息去重，避免钉钉重试导致重复执行工具或重复发送消息。
- `sessionWebhook` 只能用于当前会话快速回复，必须关注 `sessionWebhookExpiredTime`；长任务或过期场景应降级到服务端 API 或给出明确提示。
- 主动群发必须使用配置维护 `conversationId -> openConversationId` 映射；不要假设回调中的 `conversationId` 可以直接作为 `openConversationId`。
- 文件发送只允许工作目录下的安全文件，文件类型必须在白名单内，发送前必须通过媒体上传封装获取 `media_id`。
- 高风险工具、重启服务、修改配置、发送敏感信息、群发消息或文件发送必须按风险等级进入二次确认或拒绝流程。
- 所有消息、任务、工具调用、策略判断和钉钉动作都要写审计日志；日志必须脱敏。

## 接口与调试规则
- 当前首版无独立前端，主要通过钉钉消息、HTTP 调试接口、脚本和日志验证功能。
- 调试接口必须位于 `app/api/routes_debug.py`，并受 `SECURITY_ALLOW_DEBUG_ROUTES` 与 `X-Debug-Token` 保护。
- `/debug/plan` 只能生成 LLM Plan 和策略判断，不能执行真实工具。
- `/debug/run-tool` 即使在开发环境也必须经过 `PolicyGuard`，不能直接执行工具。
- 健康检查和就绪检查必须分别通过 `/health` 和 `/ready` 提供；`/ready` 可以返回配置缺失告警，但不能泄露 secret。
- 调试日志应包含 `msgId`、`task_no`、`senderStaffId`、`conversationId`、`intent`、`tool_name`、策略结果和耗时，但不得输出完整 `sessionWebhook`、`accessToken`、`appSecret` 或文件内容。
- 如果后续新增 Web 管理页面或可视化调试台，前端调用后端应统一封装 API，不要在页面里散落重复请求逻辑。

## 后端规则
- 新 API 应补充到对应 `routes_*.py`，业务逻辑放入 `agent`、`dingtalk`、`policy`、`tools` 或 service 类中，必要时补充模型和启动初始化逻辑。
- 新工具优先放在 `app/tools/`，通过现有 `ToolRegistry` 注册，保证工具名称、描述、风险等级、启用状态、参数 schema、超时时间和执行器完整。
- 新增 Windows 命令工具必须使用白名单模板、参数正则校验、危险字符过滤、超时控制、输出截断和脱敏。
- LLM Prompt、Plan Schema、工具列表摘要和 JSON 修复逻辑属于核心契约，修改时必须回归 Plan 解析、PolicyGuard 和至少一个完整回调流程。
- 钉钉回调解析、签名校验、消息去重、`sessionWebhook` 回复、私聊发送、群发消息和文件发送属于外部协议契约，修改时必须补充或更新测试。
- 配置项必须通过 `pydantic-settings`、`.env` 或 `config/*.yaml` 读取；禁止把 AppKey、AppSecret、RobotCode、Token、Webhook、用户 ID、群 ID 等真实值硬编码进源码。
- 数据库存储必须避免保存明文密钥；如需保存 `sessionWebhook`，开发环境可存原值但日志必须脱敏，生产应预留加密或最小化存储方案。
- Windows 打包、运行脚本、日志目录、工作目录和数据库路径要保持开发/服务器环境兼容。

## 验证闭环
- 声称任务完成、修复完成、测试通过或准备提交前，可以使用 `superpowers:verification-before-completion` 做最终核验；验证结论必须基于实际命令输出或明确说明无法执行的原因。
- 后端改动优先运行：`pytest`；没有测试覆盖时至少做针对性启动或接口验证，并说明残余风险。
- 静态检查优先运行：`ruff check .`，必要时运行格式化或类型检查。
- 新增功能或修复缺陷时，优先参考 `superpowers:test-driven-development` 先补失败用例或明确可观察验证；测试失败、回归异常或行为不明时，优先参考 `superpowers:systematic-debugging` 先定位根因再修复。
- LLM 相关改动需要运行 Ollama 冒烟检查：`python scripts/smoke_test_ollama.py`，或说明本地 Ollama/模型不可用导致无法执行。
- 钉钉回调相关改动需要运行模拟脚本：`python scripts/sample_dingtalk_callback.py`，或用测试覆盖签名、消息解析、去重和 orchestrator 入口。
- 工具和 PolicyGuard 改动必须至少验证一个允许场景、一个拒绝场景和一个需要确认场景。
- Windows 命令相关改动必须验证危险字符拦截、参数 schema、`shell=False` 和超时处理；测试中不得执行危险真实命令。
- 钉钉发送相关改动必须通过 mock 验证 payload，不能在单元测试中真实调用钉钉公网 API。
- 测试失败时先读取完整报错和相关日志，再修复；不要盲目改动多个无关位置。
- 如果本地环境缺少依赖、Ollama、模型、钉钉配置或 Windows 条件，必须在最终回复中明确说明哪些验证未能执行。
- 功能开发完成后，允许智能体在当前 Windows 服务器上自行使用管理员权限运行 `scripts/repackage_and_restart_windows_service.ps1`，对本项目 Windows Service（默认服务名 `DingTalkLocalLLMAgentBot`）执行重新打包、重启和健康检查；执行前应确认测试通过，执行后记录脚本参数、重启状态和健康检查结果。此授权只适用于该脚本和本项目交付验证，不得借机修改无关服务或泄露密钥。

## 文档与检查点
- 用户提出的开发需求、范围调整、验收标准和重要技术/产品决策，必须同步更新到 `docs/` 中对应项目说明文档；不能只停留在对话里。
- 行为、接口、配置、钉钉接入、Ollama 模型、工具定义、权限策略、Windows 命令、文件发送、部署方式或用户操作发生变化时，同步更新 `README.md`、`docs/` 或相关配置说明。
- 功能改动的文档同步子 Agent 要求见 Harness 工作流和 AgentHub 协作规则；本节只强调最终文档必须与实现一致。
- 每完成一个独立功能，应在最终回复中记录修改文件、验证命令和剩余风险；用户要求提交时，一个功能一个 Git commit。
- 保持 `AGENTS.md` 短小稳定。新增长期规则优先沉淀为索引或专题文档，只有会反复影响 Agent 行为的约束才写入这里。

## 禁止事项
- 禁止未经确认删除或回滚用户已有改动。
- 禁止把密钥、密码、token、数据库连接明文写入代码、日志、文档或回复。
- 禁止跳过测试就声称功能可用。
- 禁止在不理解钉钉回调、LLM Plan、PolicyGuard、工具注册、Windows 命令白名单或钉钉动作执行契约的情况下重写核心流程。
- 禁止用临时硬编码绕过签名校验、PolicyGuard、用户/群权限、风险等级、二次确认、工具白名单、文件路径校验或 accessToken 缓存。
