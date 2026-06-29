# 工具、策略与安全

## 功能概述

工具体系提供白名单能力，策略体系负责执行前决策。LLM 只能选择工具和参数，不能绕过策略直接执行。

## 执行流程

1. `ToolRegistry.from_config_file()` 读取 `config/tools.yaml`。
2. `LLMPlanner` 获取 `list_tools_for_prompt()` 的工具摘要。
3. `PolicyGuard.evaluate()` 校验工具、群、用户、参数和风险。
4. 允许执行时 `ToolRegistry.execute()` 调用 Python 函数或 Windows 命令执行器。
5. 工具返回 `ToolResult`，可携带 `suggested_actions`。

## 关键代码路径

- `app/tools/base.py`
- `app/tools/schemas.py`
- `app/tools/registry.py`
- `app/tools/windows_command.py`
- `app/tools/system_tools.py`
- `app/tools/chat_tools.py`
- `app/tools/middleware_installer.py`
- `app/tools/activation_code.py`
- `app/tools/pmgo_task.py`
- `app/policy/guard.py`
- `app/policy/loader.py`
- `app/policy/models.py`

## 权限与安全规则

- 工具必须存在、启用且有执行器。
- 群聊受群白名单和群工具权限控制。
- 用户受用户工具权限控制。
- 参数由 `args_schema` 校验。
- `L4` 拒绝，`L2/L3` 或 `requires_confirmation` 需要确认。
- Windows 命令参数禁止危险字符，并使用 `subprocess.run(..., shell=False)`。

## 配置项

- `config/tools.yaml`
- `config/policy.yaml`
- `config/groups.yaml`
- `SECURITY_REQUIRE_GROUP_WHITELIST`
- `SECURITY_DEFAULT_MAX_TOOL_TIMEOUT_SECONDS`

## 测试路径

- `tests/test_tool_registry.py`
- `tests/test_policy_guard.py`
- `tests/test_windows_command.py`
- `tests/test_tools_policy_batch_notes.py` 未发现，相关覆盖分散在工具测试中。
- `tests/test_middleware_installer_tool.py`
- `tests/test_small_talk_tool.py`
- `tests/test_approval_todo_tool.py`
- `tests/test_activation_code_tool.py`
- `tests/test_pmgo_task_tool.py`

## 维护注意事项

- 新增工具需要同步 Python 函数、`ToolRegistry.python_tools`、`config/tools.yaml`、权限配置和测试。
- 工具描述会进入 LLM prompt，应简洁准确。
- 不要暴露命令模板、密钥、路径或 webhook 给用户。

## 已知限制

- `local_http` 类型未看到完整执行实现。
- 高风险 Windows 服务重启工具存在但默认禁用。

## 待确认问题

- 审计事件是否需要统一由工具层或 Agent 层写入 `audit_logs`。

