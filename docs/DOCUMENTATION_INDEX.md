# 文档总索引

本索引按读者角色组织当前项目文档。`docs/usage/` 面向使用者、管理员和部署人员；`docs/func/` 面向开发维护和测试人员。

## Usage 文档

- [使用文档总入口](usage/README.md)
- [快速开始](usage/01_quick_start.md)
- [安装与启动](usage/02_installation_and_startup.md)
- [配置说明](usage/03_configuration.md)
- [钉钉机器人交互](usage/module_dingtalk_chat.md)
- [工具与权限](usage/module_tools_and_policy.md)
- [安装包与下载页](usage/module_installer_packages.md)
- [激活码申请审批](usage/module_activation_code.md)
- [PMGO 任务创建](usage/module_pmgo_task.md)
- [工作待办、联系人与轻量页面](usage/module_todo_contacts_pages.md)
- [常见问题](usage/99_faq.md)

## Func 文档

- [功能与技术文档总入口](func/README.md)
- [系统总览](func/00_system_overview.md)
- [代码结构](func/01_code_structure.md)
- [API 与脚本参考](func/02_api_or_command_reference.md)
- [数据模型与配置](func/03_data_model_and_config.md)
- [钉钉接入与动作执行](func/module_dingtalk_integration.md)
- [Agent 与 LangGraph 编排](func/module_agent_workflow.md)
- [工具、策略与安全](func/module_tools_policy.md)
- [激活码与 PMGO 集成](func/module_activation_pmgo_integrations.md)
- [安装包调度与下载服务](func/module_installer_download_workers.md)
- [联系人、待办与轻量页面](func/module_contacts_todo_pages.md)
- [测试与验证](func/90_testing_and_verification.md)
- [维护指南](func/91_maintenance_guide.md)

## 原有 Docs 文档入口

- [激活码申请审批流程](activation-code-approval-flow.md)
- [钉钉个人待办授权](dingtalk-personal-todo-auth.md)
- [Windows Service 部署](windows-service-deployment.md)
- [工具与策略批次说明](tools-policy-batch-notes.md)
- [LangGraph 工作流批次说明](langgraph-workflow-batch-notes.md)
- [钉钉存储批次说明](dingtalk-storage-batch-notes.md)
- [LLM Schema 批次说明](llm-schema-batch-notes.md)
- [基础能力批次说明](foundation-batch-notes.md)
- [原始计划索引](plan/README.md)
- [Superpowers 计划目录](superpowers/plans/2026-06-10-private-approval-todo.md)
- [Superpowers 规格目录](superpowers/specs/2026-06-10-private-approval-todo-design.md)

## README 入口

- [项目 README](../README.md)
- [英文 README](../README.en.md)
- [项目计划](../PLAN.md)
- [项目进度](../PROGRESS.md)
- [Agent 工作规则](../AGENTS.md)

## 按读者选择阅读路径

### 普通用户

1. [快速开始](usage/01_quick_start.md)
2. [钉钉机器人交互](usage/module_dingtalk_chat.md)
3. [工具与权限](usage/module_tools_and_policy.md)
4. [常见问题](usage/99_faq.md)

### 管理员

1. [配置说明](usage/03_configuration.md)
2. [工具与权限](usage/module_tools_and_policy.md)
3. [工作待办、联系人与轻量页面](usage/module_todo_contacts_pages.md)
4. [数据模型与配置](func/03_data_model_and_config.md)

### 部署人员

1. [安装与启动](usage/02_installation_and_startup.md)
2. [Windows Service 部署](windows-service-deployment.md)
3. [测试与验证](func/90_testing_and_verification.md)
4. [安装包与下载页](usage/module_installer_packages.md)

### 后端开发

1. [系统总览](func/00_system_overview.md)
2. [代码结构](func/01_code_structure.md)
3. [API 与脚本参考](func/02_api_or_command_reference.md)
4. [Agent 与 LangGraph 编排](func/module_agent_workflow.md)
5. [工具、策略与安全](func/module_tools_policy.md)

### 前端开发

1. [工作待办、联系人与轻量页面](usage/module_todo_contacts_pages.md)
2. [联系人、待办与轻量页面](func/module_contacts_todo_pages.md)

当前未发现独立前端工程，前端相关工作主要是 FastAPI 返回的轻量 HTML 页面和钉钉消息交互。

### 测试人员

1. [API 与脚本参考](func/02_api_or_command_reference.md)
2. [测试与验证](func/90_testing_and_verification.md)
3. [工具、策略与安全](func/module_tools_policy.md)
4. [钉钉接入与动作执行](func/module_dingtalk_integration.md)

### 运维人员

1. [安装与启动](usage/02_installation_and_startup.md)
2. [配置说明](usage/03_configuration.md)
3. [安装包调度与下载服务](func/module_installer_download_workers.md)
4. [常见问题](usage/99_faq.md)

### 后续接手维护者

1. [系统总览](func/00_system_overview.md)
2. [代码结构](func/01_code_structure.md)
3. [数据模型与配置](func/03_data_model_and_config.md)
4. [维护指南](func/91_maintenance_guide.md)
5. [多 Agent 分析摘要](_tmp_agent_reports/README.md)

