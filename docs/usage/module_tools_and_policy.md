# 工具与权限

## 模块用途

工具体系把 LLM 生成的结构化计划转换为受控执行。所有工具都需要在配置中启用，并在执行前通过 `PolicyGuard`。

## 入口路径

- 工具配置：`config/tools.yaml`
- 用户/群/风险策略：`config/policy.yaml`、`config/groups.yaml`
- 工具注册：`app/tools/registry.py`
- 策略校验：`app/policy/guard.py`

## 适用角色

- 普通用户：了解机器人能做什么。
- 管理员：配置哪些用户和群能使用哪些工具。
- 维护人员：新增或调整工具。

## 主要功能

当前配置中的工具包括：

- `introduce_robot_skills`：介绍机器人能力。
- `small_talk_chat`：闲聊兜底回复。
- `system_status`：查询服务器 CPU、内存、磁盘。
- `windows_service_status`：查询 Windows 服务状态。
- `restart_windows_service`：重启 Windows 服务，当前默认禁用并要求确认。
- `generate_text_report`：生成测试报告文件。
- `test_private_reply`：测试私聊回复。
- `test_group_reply`：测试群聊回复。
- `send_demo_group_file`：发送测试文件。
- `send_middleware_installer_package`：发送中间件平台安装包下载链接。
- `send_parameterized_platform_installer_package`：发送参数化平台安装包下载链接。
- `create_private_approval_todo`：创建工作待办测试。
- `apply_activation_code`：申请激活码审批。
- `create_pmgo_task`：创建 PMGO 任务。

## 操作步骤

1. 确认工具在 `config/tools.yaml` 中 `enabled=true`。
2. 确认用户或默认用户在 `config/policy.yaml` 中允许该工具。
3. 群聊场景确认 `config/groups.yaml` 中群已启用且允许该工具。
4. 发送自然语言指令，等待机器人执行。
5. 如果工具风险等级要求确认，按提示回复确认命令。

## 字段与参数说明

- `name`：工具名，LLM Plan 和策略校验都依赖它。
- `type`：`python_function`、`windows_command` 或预留类型。
- `risk_level`：`L0` 到 `L4`。
- `enabled`：是否可执行。
- `timeout_seconds`：工具超时。
- `response_target`：`current_session`、`private`、`group` 或 `none`。
- `response_format`：`text` 或 `markdown`。
- `args_schema`：参数必填项、类型和正则。
- `allow_any_group`：是否允许绕过群白名单限制。

## 状态说明

- 工具不存在：拒绝。
- 工具禁用：拒绝。
- 工具未注册执行器：拒绝。
- 参数不符合 schema：拒绝。
- `L2/L3` 或显式 `requires_confirmation`：进入二次确认。
- `L4`：拒绝。

## 权限说明

- 用户权限和群权限都会校验。
- Windows 命令工具只能来自配置模板，参数必须通过 schema 和危险字符过滤。
- 高风险工具必须确认或保持禁用。

## 常见问题

- LLM 识别错工具：`AgentNodes` 对激活码和 PMGO 建单有确定性纠偏，其他工具需要优化描述或测试样例。
- 工具配置了但不可用：检查 `enabled`、Python 函数注册、群权限、用户权限。
- Windows 命令执行失败：检查模板、参数正则、服务名和权限。

## 注意事项

- 不要把用户自然语言拼接为命令。
- 不要在路由或调试接口绕过 `PolicyGuard`。
- 工具描述会影响 LLM 选择，修改后应回归 planner、policy 和回调流程。

## 暂不支持或待确认能力

- `app/tools/local_http.py` 当前是占位。
- `/debug/run-tool` 当前是占位，不执行真实工具。

