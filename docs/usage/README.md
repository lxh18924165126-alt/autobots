# 使用文档总入口

钉钉本地 LLM Agent 机器人是一个部署在 Windows 服务器上的 FastAPI 后端服务，用于接收钉钉企业内部应用机器人的 HTTP 回调，调用本地 Ollama 生成结构化计划，并在策略校验后执行白名单工具或钉钉动作。

## 适合谁阅读

- 普通钉钉用户：了解如何在群聊或私聊中使用机器人。
- 管理员：配置钉钉应用、群白名单、用户权限和工具权限。
- 部署人员：安装依赖、初始化数据库、启动服务和部署 Windows Service。
- 运维人员：查看健康检查、日志、定时打包、下载页和常见故障。

## 推荐阅读顺序

1. [快速开始](01_quick_start.md)
2. [安装与启动](02_installation_and_startup.md)
3. [配置说明](03_configuration.md)
4. [钉钉机器人交互](module_dingtalk_chat.md)
5. [工具与权限](module_tools_and_policy.md)
6. [常见问题](99_faq.md)

## 使用手册索引

- [快速开始](01_quick_start.md)
- [安装与启动](02_installation_and_startup.md)
- [配置说明](03_configuration.md)
- [钉钉机器人交互](module_dingtalk_chat.md)
- [工具与权限](module_tools_and_policy.md)
- [安装包与下载页](module_installer_packages.md)
- [激活码申请审批](module_activation_code.md)
- [PMGO 任务创建](module_pmgo_task.md)
- [工作待办、联系人与轻量页面](module_todo_contacts_pages.md)
- [常见问题](99_faq.md)

## 关联入口

- 项目 README：../../README.md
- 开发维护文档：[../func/README.md](../func/README.md)
- 总文档索引：[../DOCUMENTATION_INDEX.md](../DOCUMENTATION_INDEX.md)
