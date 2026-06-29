# Windows Service 部署说明

本文记录钉钉本地 LLM Agent 机器人在 Windows 服务器上作为正式 Windows Service 运行的约定。

## 服务包装方式

- 服务名称：`DingTalkLocalLLMAgentBot`
- 显示名称：`DingTalk Local LLM Agent Bot`
- 服务包装器：WinSW
- 安装脚本：`scripts/install_windows_service.ps1`
- 重打包重启脚本：`scripts/repackage_and_restart_windows_service.ps1`
- 运行文件：`data/windows-service/DingTalkLocalLLMAgentBot.exe`
- 配置文件：`data/windows-service/DingTalkLocalLLMAgentBot.xml`
- 运行命令：`.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port <PORT>`
- 端口来源：优先读取 `.env` 中的 `PORT`，缺省为 `16498`
- 日志目录：`logs/`

安装脚本使用 WinSW 接入 Windows Service Control Manager。不要用 `sc.exe create` 直接注册 `python.exe` 或 `uvicorn.exe`，因为普通控制台进程不能正确响应 SCM 的启动、停止和状态控制。WinSW 会作为服务宿主响应 SCM，并拉起 FastAPI 子进程。

## 安装

在管理员 PowerShell 中执行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install
```

如果依赖已在当前虚拟环境中安装完成，可以跳过安装脚本内的依赖安装步骤：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install -SkipDependencyInstall
```

安装脚本会：

1. 安装 `requirements.txt`。
2. 如果本机没有 WinSW，优先通过 `winget` 安装 `CloudBees.WindowsServiceWrapper.3`。
3. 复制 WinSW 到 `data/windows-service/DingTalkLocalLLMAgentBot.exe`。
4. 生成同名 XML 配置。
5. 注册 `DingTalkLocalLLMAgentBot` 服务并设置为自动启动。
6. 配置服务失败后自动重启。
7. 启动服务。

使用 `-SkipDependencyInstall` 时，第 1 步会被跳过，其他服务刷新和启动流程不变。

## 重打包并重启

代码、依赖或服务 XML 生成逻辑变更后，可在管理员 PowerShell 中使用重打包重启脚本统一刷新 Windows Service：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1
```

该脚本只管理固定服务名 `DingTalkLocalLLMAgentBot`，会依次完成：

1. 校验项目结构、`.venv\Scripts\python.exe` 和安装脚本是否存在。
2. 校验当前 PowerShell 是否为管理员。
3. 调用 `install_windows_service.ps1 install` 重新安装或刷新 WinSW 服务。
4. 调用 `install_windows_service.ps1 restart` 重启服务。
5. 读取 Windows Service 状态。
6. 轮询健康检查地址，默认是 `http://127.0.0.1:<PORT>/health`，`PORT` 优先读取 `.env`，缺省为 `16498`。

常用参数：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -DryRun
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -SkipDependencyInstall
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -SkipHealthCheck
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -HealthUrl http://127.0.0.1:16498/health -HealthTimeoutSeconds 60
```

- `-DryRun`：只打印将要执行的安装、重启、状态查询和健康检查动作，不修改服务，也不要求管理员权限。
- `-SkipDependencyInstall`：传递给安装脚本，跳过 `pip install -r requirements.txt`。
- `-SkipHealthCheck`：跳过脚本末尾的 `/health` 轮询。
- `-SkipAdminCheck`：跳过脚本自身的管理员检查；真实安装和重启动作仍会受到安装脚本和系统权限限制。
- `-HealthUrl`、`-HealthTimeoutSeconds`：覆盖健康检查地址和等待时长。

## 运维命令

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 status
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 start
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 stop
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 restart
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 remove
```

服务启动后验证：

```powershell
Invoke-RestMethod http://127.0.0.1:16498/health
Invoke-RestMethod http://127.0.0.1:16498/ready
```

## 诊断

- 如果服务无法启动，先看 `logs/` 中 WinSW 生成的服务日志。
- 如果端口被占用，检查 `Get-NetTCPConnection -LocalPort 16498 -State Listen`。
- 如果本机健康检查正常但钉钉无响应，再检查公网回调、反向代理、内网穿透和钉钉回调路径。
- 如果服务内定时打包没有产生新安装包，先看 `data/installer-build-status.json`。该文件按任务名记录
  `waiting/running/succeeded/failed/disabled`、下次计划时间、最近一次计划时间、触发来源、
  开始/结束时间、返回码、错误摘要、stdout/stderr 尾部和独立运行日志路径。
- 每次定时打包都会在 `logs/installer-builds/` 生成独立日志。日志中包含 git pull、前置命令和
  主构建命令的开始、结束、返回码与输出；排查时优先打开状态文件里的 `last_log_path`。
- 默认启用漏跑补偿：服务启动时发现最近一次计划时间在 48 小时内且没有成功记录，会立即以
  `catch_up` 触发补跑一次。同一计划时间已有成功记录时不会重复打包。
- 如果服务内定时打包没有拉到 Gitee 最新代码，先确认服务运行账号是否具备 Git 凭据。默认
  `LocalSystem` 不会继承交互式登录用户的 Git Credential Manager 凭据；可以在
  `config/git_credentials.local.ini` 中配置 `[gitee]` 的 `username` 和 `password`，该文件已加入
  `.gitignore`，只保存在部署机器本地。
- 服务内 `git pull --ff-only` 会在命令参数中附加仓库级 `safe.directory`，用于处理服务账号为
  `LocalSystem`、仓库目录归属交互式用户时的 Git dubious ownership 校验。
- `run_service.ps1` 只用于手动诊断，不再作为长期托管方式。
