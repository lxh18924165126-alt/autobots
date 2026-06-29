---
name: agenthub-collaboration
description: Use this skill when Codex needs to plan, run, or improve multi-agent software development workflows with Codex-native subagents, AGENTS.md rules, reusable Skills, or Dmatut7/AgentHub Router/team CLI. Trigger for multi-agent collaboration, task complexity routing, PM/Explorer/Builder/Tester/Reporter workflows, MAIN/A/B/C/D role mapping, AgentHub setup/start/stop/status, Router messaging, team CLI commands, review/assign/clarify/done/fail flows, file locking, progress boards, task scheduling, protocol debugging, or turning a repeated collaboration process into a reusable skill. 中文触发场景包括：多 Agent 协作、子智能体分工、AGENTS.md 规则、Skills 固化流程、AgentHub 使用、启动团队、停止团队、查看状态、MAIN/A/B/C/D 映射、路由器消息、团队 CLI、任务分解、设计审查、进度看板、文件锁定、变更通知、协议排障。
---

# AgentHub + Codex Multi-Agent Workflow

## Purpose

Use this skill to choose and run the right level of multi-agent collaboration for software work.

It combines two layers:

- Codex-native workflow design: `AGENTS.md` for durable project rules, subagents for role-specific work, and Skills for reusable procedures.
- AgentHub infrastructure: Router, `team` CLI, `MAIN/A/B/C/D`, reliable messages, ACKs, traces, file locks, progress boards, and long-running coordination.

Treat AgentHub as optional infrastructure, not the default answer to every task. Use it when reliable multi-window messaging, state tracking, file locks, or long-running parallel work are worth the overhead.

## Decision Gate

Before starting, classify the task:

- **Single-agent**: small, localized, low-risk change; answer or implement directly.
- **Light multi-agent**: unclear codebase or moderate risk; use Explorer -> Builder -> Tester. Keep coordination local unless AgentHub is already running.
- **Full lifecycle**: complex feature, cross-module change, architecture work, migration, or ambiguous requirements; use Explorer -> PM -> Builder -> Tester -> Reporter.
- **AgentHub-managed**: long-running work, multiple independent agents/windows, strict message traceability, file-lock needs, or explicit AgentHub request; use AgentHub commands and protocol.

Do not use multiple agents just to look busy. Escalate only when parallelism or independent verification materially reduces risk.

## Core Workflow

Use this lifecycle for substantial work:

```text
explore -> plan -> confirm -> implement -> verify -> report
```

Map it to AgentHub when needed:

```text
team analyze -> team design -> user confirmation -> team schedule/run -> team board/trace -> aggregate
```

## Role Model

Prefer lifecycle roles for reasoning and handoffs:

- `Explorer`: collect context, read code, find files, map dependencies, identify risks. Does not implement.
- `PM`: clarify requirement, split tasks, define acceptance criteria, control scope.
- `Builder`: implement the smallest coherent change that satisfies the plan.
- `Tester`: run tests, lint, regression checks, and inspect likely failure modes independently.
- `Reporter`: summarize changed behavior, verification, risks, and handoff notes.

When using AgentHub `MAIN/A/B/C/D`, map lifecycle roles onto infrastructure roles:

- `MAIN`: PM + Reporter + final integrator.
- `A`: Explorer or frontend Builder, depending on task.
- `B`: backend Builder or API reviewer.
- `C`: data/schema Builder or dependency analyst.
- `D`: Tester, docs, DevOps, integration checks.

For small tasks, collapse roles:

- 1 role: Builder only, with self-check.
- 3 roles: Explorer -> Builder -> Tester.
- 5 roles: Explorer -> PM -> Builder -> Tester -> Reporter.

## Operating Rules

1. Read local project instructions first, especially `AGENTS.md`, before inventing workflow rules.
2. Put durable project-wide rules in `AGENTS.md`; put reusable repeatable procedures in Skills; put one-off task plans in the current conversation or AgentHub task messages.
3. Explore before implementing when files, dependencies, or acceptance criteria are unclear.
4. Make the PM step produce concrete acceptance criteria before Builder starts on complex work.
5. Keep implementation ownership clear. Avoid assigning overlapping write scopes unless file locks or a single integrator are in place.
6. Verify independently from the implementation path when risk is meaningful.
7. Report what changed, how it was verified, and what risk remains.

## AgentHub Use

When AgentHub is selected, locate the AgentHub repository root before running commands. Prefer a directory containing `src/cli/team.py`, `scripts/start_team.sh`, and `README.md`.

Prefer `team ...` commands when installed. If not installed, run `python3 src/cli/team.py ...` from the AgentHub repository root.

1. Start or verify the team:
   `./scripts/start_team.sh` or `team start --workspace /path/to/project`
2. Analyze an existing project before adding features:
   `team analyze --path . --feature "feature description"`
3. Generate design before complex execution:
   `team design --requirement "feature description" --existing`
4. Get explicit user approval when a design or plan materially changes scope.
5. Preview task decomposition:
   `team run --task "feature description" --design-approved --dry-run`
6. Execute only after design approval:
   `team run --task "feature description" --design-approved --wait`
7. Monitor and close the loop:
   `team board`, `team status --tasks`, `team trace --task TASK-ID`

## Messaging Discipline

When acting as an AgentHub agent and sending a message, execute the command with the shell tool:

```bash
python3 src/cli/team.py say --from MAIN --to A --text "Start reviewing docs/design.md for API contract issues"
```

Never satisfy an AgentHub messaging task by showing the command as text only. The Router only receives messages when the command is executed.

For structured workflows, prefer the typed commands:

- `team review` for MAIN-to-members review requests.
- `team assign` for task assignment.
- `team ask` for clarify or verify questions.
- `team reply` or `team send` for answers.
- `team report` for review feedback.
- `team done` and `team fail` for completion or failure.

## Safety Controls

- Use `team lock` before multiple agents might touch the same files.
- Use `team notify` when API, data model, or interface contracts change.
- Use `team progress` frequently during long tasks.
- Use `team trace` to debug missing replies, retries, or ambiguous task state.
- Treat design approval as a gate for complex work; do not skip it unless the user explicitly asks for a quick/simple flow.
- If using Codex-native subagents instead of AgentHub, give each worker disjoint file ownership and require changed file paths in final output.

## References

Load these only when needed:

- `references/decision-model.md`: when to use single-agent, Codex subagents, or AgentHub-managed collaboration.
- `references/role-model.md`: lifecycle roles, AgentHub role mapping, and handoff templates.
- `references/commands.md`: command syntax, startup, monitoring, collaboration, and troubleshooting.
- `references/protocol.md`: roles, message fields, schemas, ACKs, deadlines, and message examples.
- `references/workflows.md`: practical review, feature development, documentation, bug investigation, architecture, and skill-hardening workflows.

The source material combines Dmatut7/AgentHub repository documentation and code with a Codex-native multi-agent workflow pattern based on `AGENTS.md + subagents + Skills`.
