# 安装包与下载页

## 模块用途

服务可以按配置定时构建中间件平台和参数化平台安装包，也可以在钉钉中按需发送最新安装包下载链接。

## 入口路径

- 工具：`send_middleware_installer_package`、`send_parameterized_platform_installer_package`
- 工具代码：`app/tools/middleware_installer.py`
- 后台任务：`app/workers/task_runner.py`
- 下载页路由：`app/api/routes_downloads.py`
- 下载服务：`app/downloads/service.py`

## 适用角色

- 业务用户：在钉钉中请求安装包。
- 发布管理员：配置构建路径、Git pull、MSBuild、Inno Setup。
- 运维人员：检查定时任务日志和下载文件可用性。

## 主要功能

- 每周定时运行构建任务。
- 构建前可执行 `git pull --ff-only`。
- 中间件平台可调用 PowerShell 安装器脚本。
- 参数化平台可执行 MSBuild Release 和 Inno Setup。
- 工具会先定位最新安装包，再以该安装包打包时间为锚点，读取打包时间往前 7 天到打包时间之间的 git 日志，并生成 Markdown 简介。
- 下载页展示安装包名称、打包时间、下载次数和下载按钮。

## 操作步骤

1. 在 `.env` 中配置 `INSTALLER_BUILD_*` 或 `PARAMETERIZED_PLATFORM_BUILD_*`。
2. 确认输出目录下有安装包文件。
3. 在钉钉群里 @ 机器人要求发送对应安装包。
4. 机器人返回 Markdown 和下载链接。
5. 用户点击 `/downloads/{file_id}` 页面并下载。

## 字段与参数说明

- `INSTALLER_BUILD_WORKING_DIR`：中间件安装器工作目录。
- `INSTALLER_BUILD_SCRIPT_PATH`：中间件构建脚本。
- `PARAMETERIZED_PLATFORM_BUILD_WORKING_DIR`：参数化平台安装器工作目录。
- `PARAMETERIZED_PLATFORM_BUILD_ISS_PATH`：Inno Setup 脚本。
- `PARAMETERIZED_PLATFORM_BUILD_MSBUILD_EXECUTABLE`：MSBuild 路径。
- `PUBLIC_BASE_URL`：下载链接公开基址。
- `INSTALLER_BUILD_WEEKDAY/HOUR/MINUTE`：定时构建时间。
- `INSTALLER_BUILD_STATUS_PATH`：定时构建状态文件，默认 `./data/installer-build-status.json`。
- `INSTALLER_BUILD_RUN_LOG_DIR`：每次构建的独立日志目录，默认 `./logs/installer-builds`。
- `INSTALLER_BUILD_CATCH_UP_ENABLED`：服务启动时是否补跑最近一次漏掉的计划任务。
- `INSTALLER_BUILD_CATCH_UP_WINDOW_SECONDS`：漏跑补偿窗口，默认 172800 秒。

## 状态说明

- 找不到安装包：工具失败并回复错误。
- 缺少 `open_conversation_id`：可退回当前 `sessionWebhook` 回复。
- 下载记录存在但文件缺失：下载页返回 404。
- 下载文件路径越界：返回 404。
- 定时构建状态文件中 `status=waiting`：任务已启动调度，等待 `next_run_at`。
- 定时构建状态文件中 `status=running`：任务正在运行，查看 `last_log_path`。
- 定时构建状态文件中 `status=failed`：任务失败，查看 `last_error` 和 `last_log_path`。
- 定时构建状态文件中 `last_trigger=catch_up`：服务启动后补跑最近一次漏掉的计划任务。

## 权限说明

- 两个安装包工具在配置中允许任意群触发，但仍必须是已启用工具并经过 `PolicyGuard`。
- 参数化平台 Release 构建可能要求管理员权限；普通机器人服务不建议默认管理员运行。
- Git 凭据应放在未跟踪的 `config/git_credentials.local.ini`。

## 常见问题

- 下载链接打不开：检查 `PUBLIC_BASE_URL`、反向代理和 `/downloads/` 转发。
- 下载页 404：检查下载记录和安装包文件是否仍在允许的 Output 目录。
- 定时构建失败：先看 `data/installer-build-status.json`，再打开其中的 `last_log_path`；随后检查
  构建脚本、MSBuild、Inno Setup、权限和 Git 凭据。

## 注意事项

- 下载页不暴露服务器真实文件路径。
- 不再通过钉钉媒体上传发送大型安装包，而是发送本服务下载页链接。
- 不要提交安装包产物、构建日志和本地凭据。

## 暂不支持或待确认能力

- 未发现自动发布流水线。
- 备份下载记录和历史安装包清理策略未在仓库中实现。
