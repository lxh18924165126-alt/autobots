# 测试与验证

## 测试命令

推荐使用项目虚拟环境：

```powershell
.\.venv\Scripts\python.exe -m pytest
```

安静模式：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

针对性测试示例：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_health_ready_contract.py
```

## 静态检查

```powershell
.\.venv\Scripts\python.exe -m ruff check .
```

`pyproject.toml` 中 ruff 目标为 Python 3.10，规则选择 `E`、`F`、`I`、`UP`、`B`，行宽 100。

## 冒烟检查

LangGraph：

```powershell
python scripts/smoke_test_langgraph.py
```

Ollama：

```powershell
python scripts/smoke_test_ollama.py
```

钉钉回调模拟需要本地服务已启动：

```powershell
python scripts/sample_dingtalk_callback.py
```

Windows Service 重打包重启脚本有真实服务副作用，普通验证应优先使用 dry-run：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -DryRun -SkipDependencyInstall
```

交付到 Windows Service 前，在管理员 PowerShell 中确认测试通过后再执行真实重打包重启：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\repackage_and_restart_windows_service.ps1 -SkipDependencyInstall
```

`-DryRun` 不要求管理员权限。真实执行会刷新 `DingTalkLocalLLMAgentBot` 服务、重启服务、查询服务状态，并轮询 `/health`。如果当前环境没有管理员权限、Windows Service、`.venv` 或本地健康检查条件，应记录阻塞原因，不要把未执行写成已通过。

## 手动验收路径

1. `python scripts/init_db.py`
2. 启动服务。
3. `GET /health`
4. `GET /ready`
5. 使用 `/debug/langgraph` 验证本地编排。
6. 使用钉钉回调模拟脚本验证回调路径。
7. 在 dry-run 模式下验证群回复、私聊和下载链接动作。
8. 如本次涉及 Windows Service 部署脚本，先执行重打包重启脚本 `-DryRun`；需要交付到服务时，再在管理员 PowerShell 中执行真实重打包重启并记录服务状态和 `/health` 结果。

## CI 或发布前检查

未发现 `.github` workflow 或其他 CI 配置。发布前至少执行：

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m pytest
python scripts/smoke_test_langgraph.py
```

涉及 Ollama、钉钉、激活码、PMGO 或安装包功能时，再执行对应冒烟或 mock 测试。

## 已知警告和残余风险

- 系统默认 `python` 可能不是 3.10。
- PATH 中可能找不到 `ruff`，应使用 `.venv`。
- `sample_dingtalk_callback.py` 依赖本地服务端口。
- `smoke_test_ollama.py` 依赖本机 Ollama。
- Windows Service 安装、重打包重启和构建脚本有副作用，不应作为普通自检命令随意运行；优先用 `-DryRun` 验证命令计划。
- 当前工作树可能已有未提交业务改动，验证结果需要结合 `git status --short` 判断。
