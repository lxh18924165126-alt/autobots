# Private Approval Todo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a DingTalk personal-todo approval tool that asks two target users to authorize once, then creates personal todos with official DingTalk detail pages.

**Architecture:** Keep all real DingTalk HTTP calls in `app/dingtalk/`; keep auth and token persistence in `app/storage/`; expose authorization through a dedicated `app/api/routes_dingtalk_auth.py`; expose the user-facing behavior as a normal `ToolRegistry` Python tool guarded by `PolicyGuard`. Tests mock DingTalk APIs and prove the tool never falls back to work-todo `detailUrl`.

**Tech Stack:** FastAPI, SQLAlchemy 2.x, SQLite, Pydantic settings, httpx, pytest, ruff.

---

## File Map

- Create `app/dingtalk/contact.py`: enterprise-user and current-user contact lookup helpers.
- Create `app/dingtalk/user_auth.py`: exchange auth code and refresh user access token.
- Create `app/dingtalk/todo.py`: create personal todo through `/v1.0/todo/users/me/personalTasks`.
- Create `app/api/routes_dingtalk_auth.py`: authorization landing page and auth-code exchange endpoint.
- Create `app/tools/approval_todo.py`: `create_private_approval_todo` tool implementation.
- Modify `app/core/config.py`: add DingTalk auth and approval todo settings.
- Modify `app/storage/models.py`: add user authorization and auth state models.
- Modify `app/storage/repositories.py`: add repositories for the new models.
- Modify `app/main.py`: register the auth router.
- Modify `app/tools/registry.py`: register the new Python tool.
- Modify `config/tools.yaml`, `config/policy.yaml`, `config/groups.yaml`: expose the tool only to explicit users/groups.
- Modify `.env.example`: document new settings without secrets.
- Modify `tests/test_storage_models.py`, `tests/test_project_structure.py`.
- Create `tests/test_dingtalk_user_auth.py`, `tests/test_dingtalk_personal_todo.py`, `tests/test_dingtalk_auth_routes.py`, `tests/test_approval_todo_tool.py`.
- Modify `README.md`, `docs/tools-policy-batch-notes.md`, and add `docs/dingtalk-personal-todo-auth.md`.

---

### Task 1: Storage And Settings

**Files:**
- Modify: `app/core/config.py`
- Modify: `app/storage/models.py`
- Modify: `app/storage/repositories.py`
- Modify: `tests/test_storage_models.py`
- Modify: `tests/test_project_structure.py`
- Modify: `.env.example`

- [ ] **Step 1: Write failing storage/config tests**

Add tests that assert `init_database()` creates `dingtalk_user_authorizations` and `dingtalk_auth_states`, settings parse the new values, auth states can be created/used/expired, and user authorizations can be upserted by `user_id`.

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_storage_models.py tests/test_project_structure.py -v`

Expected: fail because models and repositories do not exist.

- [ ] **Step 2: Implement minimal models, settings, repositories**

Add settings:

```python
dingtalk_corp_id: str = ""
dingtalk_todo_auth_scopes: str = "Todo.Todo.Write,Contact.User.Read"
approval_todo_target_user_ids: str = "example_approver_userid_a,example_approver_userid_b"
approval_todo_subject: str = "私聊审批测试"
approval_todo_due_days: int = 1
approval_todo_auth_state_ttl_seconds: int = 600
```

Add models `DingTalkUserAuthorization` and `DingTalkAuthState`. Add repositories:

- `DingTalkUserAuthorizationRepository.get_by_user_id(user_id)`
- `DingTalkUserAuthorizationRepository.upsert_authorization(...)`
- `DingTalkAuthStateRepository.create_state(...)`
- `DingTalkAuthStateRepository.get_state(state)`
- `DingTalkAuthStateRepository.mark_used(state)`
- `DingTalkAuthStateRepository.mark_failed(state, error_message)`

- [ ] **Step 3: Verify storage/config tests pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_storage_models.py tests/test_project_structure.py -v`

Expected: pass.

- [ ] **Step 4: Commit**

Run:

```powershell
git add app/core/config.py app/storage/models.py app/storage/repositories.py tests/test_storage_models.py tests/test_project_structure.py .env.example
git commit -m "feat: add dingtalk todo auth storage"
```

---

### Task 2: DingTalk User Auth, Contact, And Personal Todo Clients

**Files:**
- Create: `app/dingtalk/user_auth.py`
- Create: `app/dingtalk/contact.py`
- Create: `app/dingtalk/todo.py`
- Create: `tests/test_dingtalk_user_auth.py`
- Create: `tests/test_dingtalk_personal_todo.py`
- Modify: `tests/test_project_structure.py`

- [ ] **Step 1: Write failing client tests**

Cover these behaviors with `httpx.MockTransport`:

- `exchange_auth_code()` POSTs `clientId`, `clientSecret`, `code`, `refreshToken=""`, `grantType="authorization_code"` to `https://api.dingtalk.com/v1.0/oauth2/userAccessToken`.
- `refresh_user_token()` POSTs `refreshToken`, `grantType="refresh_token"`.
- `get_current_user()` GETs `https://api.dingtalk.com/v1.0/contact/users/me` with user token header.
- `get_user_by_user_id()` POSTs `https://oapi.dingtalk.com/topapi/v2/user/get` with enterprise token query param.
- `create_personal_task()` POSTs `subject`, `description`, `dueTime` to `https://api.dingtalk.com/v1.0/todo/users/me/personalTasks` without `detailUrl`.
- non-2xx and DingTalk business errors raise `DingTalkApiError`.

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_dingtalk_user_auth.py tests/test_dingtalk_personal_todo.py -v`

Expected: fail because modules are missing.

- [ ] **Step 2: Implement clients**

Use the same error style as `app/dingtalk/sender.py` and `app/dingtalk/token.py`. Return only non-sensitive summaries from response payloads. Do not log tokens.

- [ ] **Step 3: Verify client tests pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_dingtalk_user_auth.py tests/test_dingtalk_personal_todo.py -v`

Expected: pass.

- [ ] **Step 4: Commit**

Run:

```powershell
git add app/dingtalk/user_auth.py app/dingtalk/contact.py app/dingtalk/todo.py tests/test_dingtalk_user_auth.py tests/test_dingtalk_personal_todo.py tests/test_project_structure.py
git commit -m "feat: add dingtalk personal todo clients"
```

---

### Task 3: Authorization Routes

**Files:**
- Create: `app/api/routes_dingtalk_auth.py`
- Modify: `app/main.py`
- Create: `tests/test_dingtalk_auth_routes.py`
- Modify: `tests/test_project_structure.py`

- [ ] **Step 1: Write failing route tests**

Use `TestClient` and monkeypatched service/client dependencies to cover:

- `GET /dingtalk/auth/todo/{target_user_id}` rejects target users outside config.
- valid target returns HTML containing `openAuth`, `clientId`, `corpId`, requested scopes, target user, and generated state.
- `POST /dingtalk/auth/todo/exchange` rejects missing, expired, used, or mismatched state.
- exchange calls user-token, current-user, and enterprise-user clients.
- exchange refuses unionId mismatch and does not save tokens.
- exchange saves tokens and marks state used when unionId matches.

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_dingtalk_auth_routes.py -v`

Expected: fail because route is missing.

- [ ] **Step 2: Implement route and dependency helpers**

Implement a small service inside the route module or a focused helper module if route code becomes too large. Keep HTML minimal. Never echo `auth_code`, `accessToken`, or `refreshToken`.

- [ ] **Step 3: Verify route tests pass**

Run: `.\.venv\Scripts\python.exe -m pytest tests/test_dingtalk_auth_routes.py -v`

Expected: pass.

- [ ] **Step 4: Commit**

Run:

```powershell
git add app/api/routes_dingtalk_auth.py app/main.py tests/test_dingtalk_auth_routes.py tests/test_project_structure.py
git commit -m "feat: add dingtalk todo authorization routes"
```

---

### Task 4: Approval Todo Tool And Policy Integration

**Files:**
- Create: `app/tools/approval_todo.py`
- Modify: `app/tools/registry.py`
- Modify: `config/tools.yaml`
- Modify: `config/policy.yaml`
- Modify: `config/groups.yaml`
- Create: `tests/test_approval_todo_tool.py`
- Modify: `tests/test_tool_registry.py`
- Modify: `tests/test_policy_guard.py`
- Modify: `tests/test_langgraph_orchestrator.py` if a full workflow test needs new tool visibility.

- [ ] **Step 1: Write failing tool/policy tests**

Cover:

- tool appears in prompt only when registered and enabled.
- default `users."*"` cannot run it.
- configured allowed user/group can run it and `PolicyGuard` requires confirmation.
- missing authorization returns `ok=False`, `TODO_AUTH_REQUIRED`, and private authorization-link actions for missing target users.
- valid authorizations create two personal todos using user personal tokens.
- expired access token refreshes before creating.
- one target failure returns partial summary without leaking token values.

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_approval_todo_tool.py tests/test_tool_registry.py tests/test_policy_guard.py -v
```

Expected: fail because tool and config are missing.

- [ ] **Step 2: Implement tool**

Implement `create_private_approval_todo(args, context, settings)`. Use dependency injection via `context` for tests:

- `todo_client`
- `user_auth_client`
- `authorization_repository`
- `auth_state_repository`
- `now`

Production path creates repositories from `settings.database_url` and clients from configured settings. Build authorization links as `f"{settings.public_base_url}/dingtalk/auth/todo/{user_id}"`.

- [ ] **Step 3: Wire registry and configs**

Register the Python function in `ToolRegistry.python_tools`. Add YAML tool definition with `risk_level: L2`, `requires_confirmation: true`, `response_target: current_session`, `response_format: markdown`. Add the tool only to explicit users/groups, not to `users."*"`.

- [ ] **Step 4: Verify tool/policy tests pass**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_approval_todo_tool.py tests/test_tool_registry.py tests/test_policy_guard.py -v
```

Expected: pass.

- [ ] **Step 5: Commit**

Run:

```powershell
git add app/tools/approval_todo.py app/tools/registry.py config/tools.yaml config/policy.yaml config/groups.yaml tests/test_approval_todo_tool.py tests/test_tool_registry.py tests/test_policy_guard.py tests/test_langgraph_orchestrator.py
git commit -m "feat: add private approval todo tool"
```

---

### Task 5: Documentation, Full Verification, And Review

**Files:**
- Modify: `README.md`
- Modify: `docs/tools-policy-batch-notes.md`
- Create: `docs/dingtalk-personal-todo-auth.md`

- [ ] **Step 1: Dispatch docs worker**

Docs worker owns only `README.md`, `docs/tools-policy-batch-notes.md`, and `docs/dingtalk-personal-todo-auth.md`. It must document required DingTalk permissions, user authorization flow, config, tool usage, and limitations.

- [ ] **Step 2: Run full verification**

Run:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
```

Expected: all tests pass and ruff reports no errors.

- [ ] **Step 3: Run final code review subagent**

Reviewer checks the full branch against `docs/superpowers/specs/2026-06-10-private-approval-todo-design.md` and this plan. Critical and important issues must be fixed before final reporting.

- [ ] **Step 4: Commit docs and review fixes**

Run:

```powershell
git add README.md docs/tools-policy-batch-notes.md docs/dingtalk-personal-todo-auth.md
git commit -m "docs: document private approval todo authorization"
```

If review fixes touch code, commit them separately with a focused message.

---

## Final Checklist

- `create_private_approval_todo` is a normal registered tool and never bypasses `PolicyGuard`.
- L2 confirmation is required before tool execution.
- The tool creates only personal todos through `/v1.0/todo/users/me/personalTasks`.
- Work todo `detailUrl` is not used.
- Target users must authorize before personal todos can be created.
- Token values, auth codes, app secrets, and session webhooks are not logged or returned.
- `pytest` passes.
- `ruff check .` passes.
