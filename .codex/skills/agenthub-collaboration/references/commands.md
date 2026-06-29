# AgentHub Commands

## Entry Points

Prefer installed `team` commands. If `team` is unavailable, run from the AgentHub repository root:

```bash
python3 src/cli/team.py <command> ...
```

Main shell scripts:

```bash
./scripts/start_team.sh
./scripts/status_team.sh
./scripts/stop_team.sh
```

Default Router URL:

```text
http://127.0.0.1:8765
```

## Environment

- OS target: macOS.
- Python: 3.8+.
- Terminal adapters: `terminal`, `iterm2`, `tmux`.
- AI CLI path: controlled by `CODEX_PATH`, default `codex`.
- Terminal adapter: controlled by `TERMINAL_ADAPTER`, default `terminal`.

Common parser options:

```bash
team <command> --workspace /path/to/project --router-url http://127.0.0.1:8765
```

## Start And Status

```bash
team start --workspace /path/to/project
team start --workspace . --roles MAIN,A,B,C,D
team start --workspace . --terminal-adapter terminal --codex-path codex
team status
team status --tasks
team trace --task TASK-001
team trace --id MESSAGE-ID
team inbox --agent A --limit 5
team listen --agent A --follow
```

Raw Router checks:

```bash
curl http://127.0.0.1:8765/health
curl http://127.0.0.1:8765/status
```

## Analyze, Design, Schedule, Run

Use these for complex or multi-file work:

```bash
team analyze --path . --feature "添加用户评论功能"
team design --requirement "用户评论功能" --existing
team schedule --task "用户评论功能" --files "src/api.py,src/ui.tsx"
team run --task "用户评论功能" --design-approved --dry-run
team run --task "用户评论功能" --design-approved --wait
```

`team run` options:

- `--task`: required task description.
- `--files`: comma-separated impacted files.
- `--context`: extra context.
- `--dry-run`: output schedule only.
- `--wait`: wait for subtasks.
- `--wait-timeout`: default 3600 seconds.
- `--design-approved`: required gate for confirmed design.

## Messaging

Use the shell tool to execute these commands. Do not just print them.

Simple message:

```bash
team say --from MAIN --to A --text "Review docs/design.md for API issues"
```

Reply to a correlated message:

```bash
team reply --from A --to MAIN --corr MESSAGE-ID --text "No blocking issues found"
```

Ask/answer style:

```bash
team ask --from A --to MAIN --task TASK-001 --action clarify \
  --code-path "src/router.py#L145" \
  --question "retry backoff 是否需要指数退避？" \
  --context "当前实现是固定 500ms"

team send --from MAIN --to A --task TASK-001 --corr MESSAGE-ID \
  --body '{"answer":"使用指数退避，最大 30s","doc_updated":true}'
```

Review request:

```bash
team review --from MAIN --to A,B,C,D --task DOC-001 \
  --file docs/design.md \
  --focus func,security,docs \
  --review-deadline 3600
```

Assignment:

```bash
team assign --from MAIN --to B --task TASK-001 \
  --deadline 3600 \
  --files "src/api/auth.py,tests/test_auth.py" \
  --success-criteria "OAuth endpoints implemented, tests pass" \
  --dependencies "DOC-001"
```

Completion and failure:

```bash
team done --from B --to MAIN --task TASK-001 --corr MESSAGE-ID \
  --body '{"status":"completed","summary":"Implemented endpoints and tests"}'

team fail --from B --to MAIN --task TASK-001 --corr MESSAGE-ID \
  --reason missing_dependency --blocked-by TASK-000
```

## Progress, Locks, Changes

Progress board:

```bash
team board
team board --task TASK-001
team watch --interval 2
```

Report work state:

```bash
team progress --task TASK-001 --percent 50 --status in_progress --step "实现登录 API" --agent B
team activity --agent B --task TASK-001 --status "测试中"
```

File locks:

```bash
team lock --files "src/api/auth.py,src/models/user.py" --task TASK-001 --reason "实现登录" --agent B
team lock --files "src/api/auth.py" --task TASK-001 --unlock --agent B
team lock --files ignored --task TASK-001 --list
```

Interface change notification:

```bash
team notify --task TASK-001 --interface "POST /api/login" --change-type modify \
  --old-value '{"username":"string"}' \
  --new-value '{"username":"string","remember_me":"boolean"}' \
  --reason "新增记住密码功能" \
  --agent B
```

## Troubleshooting

Router will not start:

```bash
lsof -i :8765
kill -9 <PID>
```

Agent cannot connect:

```bash
curl http://127.0.0.1:8765/status
```

Permission denied:

```bash
chmod +x scripts/*.sh
```

Common causes:

- `Connection refused`: start Router first.
- `Agent not found`: use `MAIN`, `A`, `B`, `C`, or `D`, and verify presence.
- `Message timeout`: inspect Router logs and `team trace`.
- Terminal windows do not open: verify macOS and `TERMINAL_ADAPTER`.
