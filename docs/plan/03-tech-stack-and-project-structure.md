技术栈要求：
1. Python 3.10
2. FastAPI
3. Uvicorn
4. Pydantic v2
5. pydantic-settings
6. httpx
7. SQLAlchemy 2.x
8. SQLite 作为默认数据库
9. PyYAML
10. python-dotenv
11. psutil
12. pytest
13. pytest-asyncio
14. ruff
15. LangGraph
16. langgraph-checkpoint-sqlite，优先使用；如果安装或 API 适配存在问题，必须降级 MemorySaver 跑通，并写明 TODO
17. aiosqlite，如果使用 AsyncSqliteSaver
18. 不要引入 PydanticAI、AutoGen、CrewAI。
19. 不要使用 LangChain create_agent。
20. 如 LangGraph 依赖带入 langchain-core，允许使用基础消息类型，但不要使用 LangChain Agent 执行器。

requirements.txt 必须包含：
fastapi
uvicorn[standard]
pydantic>=2
pydantic-settings
httpx
SQLAlchemy>=2
PyYAML
python-dotenv
psutil
pytest
pytest-asyncio
ruff
langgraph
langgraph-checkpoint-sqlite
aiosqlite

请生成以下项目结构：

dingtalk-local-llm-agent-bot/
  README.md
  AGENTS.md
  PLAN.md
  PROGRESS.md
  .env.example
  .gitignore
  requirements.txt
  pyproject.toml
  run_dev.ps1
  run_dev.bat
  docs/
  scripts/
    init_db.py
    smoke_test_ollama.py
    sample_dingtalk_callback.py
    smoke_test_langgraph.py
  config/
    tools.yaml
    policy.yaml
    groups.yaml
  app/
    __init__.py
    main.py
    core/
      __init__.py
      config.py
      logging.py
      errors.py
      constants.py
      redaction.py
      time_utils.py
    api/
      __init__.py
      routes_health.py
      routes_dingtalk.py
      routes_debug.py
    dingtalk/
      __init__.py
      models.py
      signature.py
      receiver.py
      token.py
      sender.py
      media.py
      actions.py
      errors.py
    llm/
      __init__.py
      client.py
      ollama_client.py
      planner.py
      prompts.py
      schemas.py
      json_utils.py
    agent/
      __init__.py
      state.py
      graph.py
      nodes.py
      orchestrator.py
      workflow.py
      confirmation.py
      checkpoints.py
    policy/
      __init__.py
      guard.py
      models.py
      loader.py
    tools/
      __init__.py
      base.py
      registry.py
      schemas.py
      system_tools.py
      windows_command.py
      local_http.py
      file_tools.py
    storage/
      __init__.py
      db.py
      models.py
      repositories.py
    workers/
      __init__.py
      task_runner.py
    utils/
      __init__.py
      paths.py
      validation.py
      markdown.py
  tests/
    __init__.py
    test_signature.py
    test_llm_json_utils.py
    test_policy_guard.py
    test_tool_registry.py
    test_windows_command.py
    test_dingtalk_sender_payloads.py
    test_callback_flow.py
    test_token_cache.py
    test_langgraph_state.py
    test_langgraph_routing.py
    test_langgraph_orchestrator.py

