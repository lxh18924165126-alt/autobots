# 维护指南

## 如何新增模块

1. 先确认模块属于 `api`、`dingtalk`、`llm`、`agent`、`policy`、`tools`、`storage`、`workers`、`activation`、`pmgo` 或新边界。
2. 保持业务逻辑不堆在路由层。
3. 为新增模块补充测试和文档。
4. 如果跨模块影响安全、钉钉协议、工具执行或数据模型，先写方案并做回归验证。

## 如何新增 API

1. 在对应 `app/api/routes_*.py` 中添加路由。
2. 业务逻辑放入 service、工具或对应领域模块。
3. 增加鉴权、开关、错误处理和测试。
4. 在 [02_api_or_command_reference.md](02_api_or_command_reference.md) 更新 API 表。

## 如何新增工具

1. 在 `app/tools/` 增加工具函数或执行器。
2. 在 `ToolRegistry.python_tools` 显式注册。
3. 在 `config/tools.yaml` 增加工具定义、风险等级、参数 schema、超时和响应目标。
4. 在 `config/policy.yaml` 和必要的 `config/groups.yaml` 配置权限。
5. 增加允许、拒绝、需要确认和参数非法测试。
6. 更新使用文档和维护文档。

## 如何新增配置

1. 在 `app/core/config.py::Settings` 增加字段。
2. 在 `.env.example` 增加模板项，不写真实密钥。
3. 更新 [../usage/03_configuration.md](../usage/03_configuration.md) 和 [03_data_model_and_config.md](03_data_model_and_config.md)。
4. 为默认值和读取行为补充测试。

## 如何新增测试

- 路由：使用 FastAPI TestClient 或异步 client，mock 外部 API。
- 钉钉发送：只验证 payload，不真实调用公网 API。
- 工具：覆盖参数校验、策略允许/拒绝、动作输出。
- Windows 命令：验证危险字符、schema、`shell=False` 和超时，不执行危险真实命令。
- LLM：mock Ollama 输出，覆盖 JSON 修复和 Plan 解析。

## 如何修改数据模型

1. 阅读 `app/storage/models.py` 和 repositories。
2. 当前没有正式迁移机制，修改表结构前必须设计兼容策略。
3. 更新 `scripts/init_db.py` 相关验证。
4. 补充存储测试。
5. 更新 [03_data_model_and_config.md](03_data_model_and_config.md)。

## 如何同步文档

- 用户行为或部署方式变更：更新 `docs/usage/`。
- API、数据模型、模块边界、工具契约变更：更新 `docs/func/`。
- 新增专题说明：在 [../DOCUMENTATION_INDEX.md](../DOCUMENTATION_INDEX.md) 加入口。
- 历史计划和批次文档不要当作当前实现说明；需要时标注差异。

## 维护注意事项

- 不要绕过 `PolicyGuard`。
- 不要在 LLM 层执行工具。
- 不要在业务流程中散落钉钉 HTTP 调用。
- 不要提交 `.env`、数据库、日志、本地凭据和构建产物。
- 修改钉钉回调、Plan schema、PolicyGuard、工具注册、Windows 命令和钉钉动作时必须回归相关测试。

