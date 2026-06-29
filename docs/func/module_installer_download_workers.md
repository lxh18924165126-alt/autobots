# 安装包调度与下载服务

## 功能概述

安装包模块负责服务内定时构建、钉钉按需发送安装包下载链接、下载记录登记和 HTML 下载页。

## 执行流程

1. `app/main.py` lifespan 创建并启动 runner。
2. `WeeklyPowerShellTaskRunner` 启动时检查最近一次计划时间是否在补偿窗口内且缺少成功记录；命中时以
   `catch_up` 触发补跑。
3. `WeeklyPowerShellTaskRunner` 到达配置时间后运行 git pull、构建脚本、MSBuild 或 Inno Setup。
4. runner 将调度状态写入状态 JSON，并为每次运行生成独立日志。
5. 用户在钉钉中请求安装包时，工具查找 Output 目录最新文件。
6. `register_download_file()` 登记下载记录，并从文件 mtime 得到安装包打包时间。
7. 工具以最新安装包打包时间为锚点，读取打包时间往前 7 天到打包时间之间的 git 日志。
8. 工具基于该时间窗内的 git 日志生成改动摘要和 Markdown。
9. 钉钉返回 `/downloads/{file_id}` 链接。

## 关键代码路径

- `app/workers/task_runner.py`
- `app/tools/middleware_installer.py`
- `app/downloads/service.py`
- `app/api/routes_downloads.py`
- `app/llm/git_summary.py`

## 后端 API

- `GET /downloads/{file_id}`
- `GET /downloads/{file_id}/file`

## 数据模型

- `download_files`
- 定时构建状态文件：默认 `data/installer-build-status.json`，按任务名保存
  `waiting/running/succeeded/failed/disabled`、下次计划时间、最近计划时间、触发来源、开始/结束时间、
  返回码、错误摘要、stdout/stderr 尾部和 `last_log_path`。
- 定时构建运行日志：默认 `logs/installer-builds/*.log`，每次运行一个文件。

## 权限与安全规则

- 下载文件必须位于允许的 Output 目录。
- 下载页不展示本地真实路径。
- Git 凭据通过未跟踪 ini 文件和临时环境传递，不拼接进命令行。
- 子进程使用参数数组，不使用 shell 字符串拼接。

## 配置项

- `INSTALLER_BUILD_SCHEDULER_ENABLED`
- `INSTALLER_BUILD_SCRIPT_PATH`
- `INSTALLER_BUILD_WORKING_DIR`
- `INSTALLER_BUILD_WEEKDAY/HOUR/MINUTE`
- `INSTALLER_BUILD_STATUS_PATH`
- `INSTALLER_BUILD_RUN_LOG_DIR`
- `INSTALLER_BUILD_CATCH_UP_ENABLED`
- `INSTALLER_BUILD_CATCH_UP_WINDOW_SECONDS`
- `INSTALLER_BUILD_GIT_*`
- `PARAMETERIZED_PLATFORM_BUILD_*`
- `PUBLIC_BASE_URL`

## 测试路径

- `tests/test_installer_build_scheduler.py`
- `tests/test_middleware_installer_tool.py`
- `tests/test_download_hosting.py`
- `tests/test_git_summary.py`

## 维护注意事项

- 构建自动化和机器人服务权限应分开评估。
- 参数化平台 Release 构建可能要求管理员权限。
- 定时构建失败时先读状态文件，再打开 `last_log_path` 对应的独立日志。
- 服务如果错过最近一次计划时间，默认会在 48 小时窗口内补跑；已有成功记录时不会重复打包。
- 变更下载路由时同步反向代理配置和 README。

## 已知限制

- 未发现 CI 或发布流水线。
- 未发现下载记录清理策略。

## 待确认问题

- 生产环境是否应将构建任务拆出为 Windows 计划任务。
