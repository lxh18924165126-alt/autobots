# 安装与启动

## 环境要求

- Windows 服务器或 Windows 开发机。
- Python 3.10。当前本机 `py -3.10` 可用；系统默认 `python` 可能不是 3.10。
- 可访问本机或内网 Ollama 服务。
- 钉钉企业内部应用机器人后台配置权限。
- 如启用参数化平台 Release 构建，需要部署机具备对应 MSBuild、Inno Setup 和必要权限。

## 安装依赖

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

依赖由 `requirements.txt` 管理，包括 FastAPI、Uvicorn、Pydantic、SQLAlchemy、httpx、LangGraph、pytest 和 ruff。

## 配置文件

```powershell
copy .env.example .env
```

编辑 `.env` 时只填写当前部署环境需要的值。不要提交 `.env`、真实密钥、真实 token、本地数据库、日志或本地凭据文件。

## 初始化步骤

```powershell
python scripts/init_db.py
```

该脚本会创建 SQLite 表，并确保 `data/`、`logs/`、`workspace/` 运行目录存在。

## 启动命令

开发启动：

```powershell
.\run_dev.ps1
```

手动诊断式启动：

```powershell
.\run_service.ps1
```

直接启动：

```powershell
uvicorn app.main:app --host 0.0.0.0 --port 16498
```

Windows Service 安装需要管理员 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install
```

如果依赖已经安装，可以跳过依赖安装：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\install_windows_service.ps1 install -SkipDependencyInstall
```

服务名为 `DingTalkLocalLLMAgentBot`，常用操作是 `status`、`start`、`stop`、`restart`、`remove`。

代码或服务包装配置更新后，可在管理员 PowerShell 中重新安装/刷新并重启服务：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1
```

该脚本会调用 Windows Service 安装脚本刷新服务、重启 `DingTalkLocalLLMAgentBot`，然后检查服务状态和 `/health`。正式执行前可先使用 `-DryRun` 预览动作；如依赖已安装，可追加 `-SkipDependencyInstall`；只想跳过健康检查时可追加 `-SkipHealthCheck`。

## 健康检查与运行验证

```powershell
Invoke-RestMethod http://127.0.0.1:16498/health
Invoke-RestMethod http://127.0.0.1:16498/ready
```

可选冒烟命令：

```powershell
python scripts/smoke_test_langgraph.py
python scripts/smoke_test_ollama.py
```

`sample_dingtalk_callback.py` 需要服务已在 `127.0.0.1:16498` 启动：

```powershell
python scripts/sample_dingtalk_callback.py
```

## 常见启动失败原因

- 使用了系统默认 Python 3.13，而不是 Python 3.10。
- 未创建 `.venv` 或未安装依赖。
- 未复制 `.env`，或 `.env` 中端口、路径、Ollama 地址不正确。
- `data/` 或 `logs/` 目录权限不足。
- Ollama 未启动，`/ready` 会返回 Ollama 检查失败信息。
- Windows Service 安装不是管理员 PowerShell。
- 重打包重启脚本执行失败时，先用 `-DryRun` 确认项目路径、服务名和健康检查地址，再查看 `logs/` 下的 WinSW 服务日志。
- 参数化平台构建启用但缺少 MSBuild、Inno Setup 或管理员权限。
