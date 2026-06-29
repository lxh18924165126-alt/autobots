目标模式运行要求：
1. 先创建 PLAN.md，列出 6 个里程碑：
   - M1 项目骨架、配置、日志、错误基类
   - M2 数据库、钉钉模型、验签、回调路由
   - M3 Ollama LLMClient、JSON 修复、PlanResponse
   - M4 ToolRegistry、PolicyGuard、WindowsCommandExecutor
   - M5 LangGraph StateGraph 工作流跑通
   - M6 钉钉动作执行器、测试、README、smoke scripts
2. 创建 PROGRESS.md，并在每个里程碑完成后追加：
   - 已完成内容
   - 已运行命令
   - 结果
   - 遗留问题
3. 每个里程碑必须运行相关测试，不要等最后才跑。
4. 如果测试失败，必须先修复失败，再进入下一里程碑。
5. 最终必须运行：
   - python scripts/init_db.py
   - python scripts/smoke_test_langgraph.py
   - python scripts/smoke_test_ollama.py，如果本地 Ollama 可访问；如果不可访问，要输出清晰 warning，但不能让核心测试失败
   - pytest
   - ruff check .
   - uvicorn app.main:app --host 0.0.0.0 --port 16498
6. 最终必须证明：
   - GET /health 正常
   - GET /ready 正常
   - scripts/sample_dingtalk_callback.py 能模拟回调并经过 LangGraph workflow
7. 如果 Codex 不能长期保持服务进程运行，可以用短命令启动 uvicorn 后请求 /health，再关闭进程。
8. 不要把“未验证”写成“完成”。所有验收项必须有命令输出或明确说明被环境阻塞。

