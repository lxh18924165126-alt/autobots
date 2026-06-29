# Agent 与 LangGraph 编排

## 功能概述

Agent 编排层把钉钉消息转换为 LangGraph 状态流，串联 LLM Plan、策略校验、二次确认、工具执行、结果摘要、动作发送和审计事件。

## 执行流程

```mermaid
stateDiagram-v2
    [*] --> load_context_node
    load_context_node --> plan_node
    plan_node --> policy_node: run_tool
    plan_node --> decide_actions_node: chat/reject/no_action
    plan_node --> error_node: error
    policy_node --> confirmation_node: require_confirmation
    policy_node --> execute_tool_node: allowed
    policy_node --> decide_actions_node: denied
    confirmation_node --> send_actions_node: pending/cancelled
    execute_tool_node --> summarize_node
    summarize_node --> decide_actions_node
    decide_actions_node --> send_actions_node
    send_actions_node --> audit_node
    error_node --> audit_node
    audit_node --> [*]
```

## 关键代码路径

- `app/agent/orchestrator.py`
- `app/agent/graph.py`
- `app/agent/nodes.py`
- `app/agent/state.py`
- `app/agent/confirmation.py`
- `app/agent/checkpoints.py`
- `app/llm/planner.py`
- `app/llm/schemas.py`
- `app/llm/prompts.py`
- `app/llm/json_utils.py`

## Plan Schema

`PlanResponse` 字段包括：

- `intent`
- `confidence`
- `user_message_summary`
- `tool_name`
- `tool_args`
- `risk_level`
- `need_confirmation`
- `confirmation_text`
- `response_target`
- `response_format`
- `reply_text`
- `reasoning_summary`

## 状态流转

- `PENDING_CONFIRMATION`：需要用户确认。
- `CONFIRMED`：确认后跳过确认门，但重新经过 `PolicyGuard`。
- `CANCELLED`：用户取消。
- `EXPIRED`：确认任务过期。
- `COMPLETED` 或 `FAILED`：确认任务恢复执行后的结果。

确认命令支持两种形式：

- 短命令：`确认`、`取消`。仅当同一会话、当前发送人只有一个未过期 `PENDING_CONFIRMATION` 任务时自动匹配。
- 带任务号命令：`确认 task-xxxx`、`取消 task-xxxx`。当同一会话中当前用户存在多个待确认任务时必须使用，管理员代确认也建议使用该形式。

短命令匹配不到待确认任务时返回“当前没有待确认任务”；匹配到多条时返回“存在多个待确认任务”，并提示用户带 `task_no` 重试。群聊确认仍需 @ 机器人，确认识别发生在 LLM Planner 之前。

## 群聊/用户分区记忆

记忆能力分为两层：

- SQLite 短期记忆：保存当前会话内必要上下文，隔离键为 `conversation_id + sender_staff_id`。
- 本地 OSS mem0 长期语义记忆：只在长期记忆配置显式开启后使用，默认关闭。

长期记忆调用约定：

- 群聊作用域：`user_id=dingtalk:g:{conversation_id}:u:{sender_staff_id}`。
- 私聊作用域：`user_id=dingtalk:private:u:{sender_staff_id}`。
- `agent_id=dingtalk-local-llm-agent-bot`。
- `run_id=thread_id`，与 LangGraph 本轮会话线程保持一致。

`load_context_node` 可读取当前用户当前会话的短期记忆，并在长期记忆开启时检索同一作用域的语义记忆。结果写入应放在策略、工具执行和动作决策之后做保守过滤：敏感内容、高风险工具结果、策略拒绝、安全拒绝和不确定来源内容不得写入长期记忆。

用户要求“忘掉当前会话我的记忆”时，只删除当前 `conversation_id + sender_staff_id` 对应的短期记忆，以及当前作用域的 mem0 长期记忆；不得跨群、跨私聊或跨用户删除。该操作仍应记录审计事件，但日志不得写入被删除的原始记忆内容。

## 权限与安全规则

- LLM 不能执行工具。
- `execute_tool_node()` 要求 `policy_decision.allowed`。
- 激活码申请和 PMGO 建单有确定性意图纠偏。
- 闲聊或低置信消息会归入 `small_talk_chat`，仍经过工具注册、策略和审计。
- 长期记忆写入不得绕过 `PolicyGuard` 的结果，也不得保存敏感内容或高风险工具输出。

## 测试路径

- `tests/test_langgraph_state.py`
- `tests/test_langgraph_routing.py`
- `tests/test_langgraph_orchestrator.py`
- `tests/test_llm_planner.py`
- `tests/test_llm_json_utils.py`
- `tests/test_confirmation.py`

## 维护注意事项

- 修改 Prompt、Plan schema、JSON 修复或节点边时，应回归 planner、PolicyGuard 和完整回调流程。
- 新增节点应保持小函数，并在 `AgentGraphFactory` 接入。
- checkpoint 模式需要结合部署环境验证。
- 修改记忆作用域、写入过滤或忘记命令时，应覆盖群聊同群不同用户、私聊同用户、策略拒绝不写入和忘记当前会话四类场景。

## 已知限制

- `app/agent/workflow.py` 是占位。
- `/debug/plan` 当前不调用真实 planner。

## 待确认问题

- `audit_node()` 当前未看到实际持久化 `audit_logs`。
