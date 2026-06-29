# 系统总览

## 项目定位

钉钉本地 LLM Agent 机器人是部署在 Windows 服务器上的 FastAPI 后端服务。它通过钉钉企业内部应用机器人 HTTP 回调接收文本指令，调用本地 Ollama LLM 生成结构化 `PlanResponse`，再由独立策略层校验并执行白名单工具或钉钉动作。

## 技术栈

- 语言：Python 3.10
- Web：FastAPI、Uvicorn
- 配置：Pydantic v2、pydantic-settings、python-dotenv、PyYAML
- 数据：SQLite、SQLAlchemy 2.x
- LLM：Ollama、本地模型
- 编排：LangGraph StateGraph
- HTTP：httpx
- 系统信息：psutil
- 测试与静态检查：pytest、pytest-asyncio、ruff

## 目录结构

```text
app/
  api/        HTTP 路由
  dingtalk/   钉钉协议、发送、token、待办、通讯录
  llm/        Ollama、Prompt、Plan schema、JSON 解析
  agent/      LangGraph 编排、节点、确认任务
  policy/     权限和风险策略
  tools/      工具注册与执行
  storage/    SQLite 和 SQLAlchemy repository
  workers/    后台定时构建任务
  activation/ 激活码系统集成
  pmgo/       PMGO 任务集成
  downloads/  下载记录和链接服务
config/       YAML 配置
scripts/      初始化、冒烟、服务安装脚本
tests/        单元与流程测试
docs/         项目文档
```

## 架构图

```mermaid
flowchart TD
    DingTalk["钉钉 HTTP 回调"] --> Routes["FastAPI 路由"]
    Routes --> Receiver["DingTalk receiver"]
    Receiver --> Store["SQLite 消息/会话记录"]
    Receiver --> Orchestrator["AgentOrchestrator"]
    Orchestrator --> Graph["LangGraph StateGraph"]
    Graph --> Planner["LLMPlanner + Ollama"]
    Planner --> Plan["PlanResponse"]
    Plan --> Policy["PolicyGuard"]
    Policy --> Registry["ToolRegistry"]
    Registry --> Tools["Python 工具 / Windows 命令"]
    Tools --> Actions["ActionDirective"]
    Actions --> Sender["DingTalkActionExecutor / Sender"]
    Sender --> DingTalkOut["群回复 / 私聊 / 群推送 / 文件"]
```

## 主要运行流程

1. `POST /robot/chat` 或 `/dingtalk/callback` 接收钉钉回调。
2. 验签开启时校验 `timestamp` 和 `sign`。
3. `process_callback()` 解析消息、保存消息、保存会话、用 `msgId` 去重。
4. 群聊非 @、非文本、空文本按规则短路。
5. 确认命令优先交给 `ConfirmationManager`。
6. 普通消息进入 `AgentOrchestrator.invoke()`。
7. LangGraph 执行 plan、policy、confirmation、execute、summarize、action、audit 节点。
8. `DingTalkActionExecutor` 统一处理 session 回复、私聊、群推送和文件动作。

## 模块依赖关系

- `api` 依赖 `dingtalk.receiver`、`activation.service`、`downloads.service` 等服务层。
- `agent` 依赖 `llm`、`policy`、`tools`、`dingtalk.actions`、`storage`。
- `tools` 可依赖外部集成服务，但不能绕过 `PolicyGuard`。
- `dingtalk` 封装所有钉钉协议与发送细节。
- `storage` 不依赖业务编排。

## 关键设计约束

- LLM 只能输出结构化 Plan，不能直接执行工具。
- 所有工具执行前必须经过 `PolicyGuard`。
- Windows 命令必须来自白名单模板并使用 `shell=False`。
- 钉钉动作必须通过 `DingTalkActionExecutor` 或 `DingTalkSender`。
- 生产环境不应关闭回调签名校验。
- 群聊只处理 @ 机器人的文本消息。
- `sessionWebhook`、accessToken、AppSecret、HMAC secret 和完整激活码不得泄露。

## 实现差异与待确认

- `audit_logs` 表和 repository 已存在，但当前 `audit_node()` 只追加状态事件，未看到真实写入审计表。
- `app/tools/local_http.py`、`app/agent/workflow.py` 为占位。
- `/debug/plan` 与 `/debug/run-tool` 是占位，不执行真实计划或工具。
