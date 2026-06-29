# Role Model

## Lifecycle Roles

### Explorer

Purpose: build an accurate map of the current system.

Responsibilities:

- Read `AGENTS.md`, project docs, package manifests, tests, and relevant files.
- Identify likely files and dependencies.
- Surface constraints, risk areas, and missing information.
- Avoid implementation unless explicitly assigned.

Useful output:

```text
Context:
- Relevant files:
- Existing patterns:
- Risks:
- Open questions:
```

### PM

Purpose: turn the user request and Explorer findings into executable work.

Responsibilities:

- Clarify requirement and scope.
- Define acceptance criteria.
- Split work by ownership boundary.
- Decide single-agent, light multi-agent, full lifecycle, or AgentHub-managed mode.
- Keep scope controlled.

Useful output:

```text
Goal:
Acceptance criteria:
Work split:
Dependencies:
Verification:
```

### Builder

Purpose: implement the smallest coherent change.

Responsibilities:

- Follow existing code patterns.
- Edit only owned files or assigned scope.
- Add focused tests when risk warrants.
- Report changed files and implementation notes.

Useful output:

```text
Changed files:
Implementation:
Known limitations:
```

### Tester

Purpose: independently verify behavior.

Responsibilities:

- Run relevant tests, lint, build, or manual checks.
- Check edge cases and likely regressions.
- Confirm acceptance criteria.
- Report exact commands and outcomes.

Useful output:

```text
Verification:
- Command:
- Result:
Issues found:
Residual risk:
```

### Reporter

Purpose: produce the final user-facing delivery summary.

Responsibilities:

- Summarize final state.
- Include verification.
- Mention risks or incomplete checks.
- Keep the answer concise and actionable.

Useful output:

```text
Summary:
Verification:
Risks:
```

## Mapping To AgentHub Roles

AgentHub has infrastructure roles `MAIN/A/B/C/D`. Map lifecycle roles dynamically instead of hard-coding only by technology.

Default mapping:

| Lifecycle role | AgentHub role | Notes |
| --- | --- | --- |
| PM | `MAIN` | Owns scope, acceptance criteria, scheduling, final decisions |
| Reporter | `MAIN` | Aggregates and reports final result |
| Explorer | `A` | Can also be split across A/B/C by domain |
| Builder | `B` or `C` | Choose based on file ownership and domain |
| Tester | `D` | Tests, docs, DevOps, integration checks |

Domain mapping remains useful when implementation is clearly layered:

| Domain | AgentHub role |
| --- | --- |
| Frontend/UI | `A` |
| Backend/API | `B` |
| Database/Data | `C` |
| Tests/Docs/DevOps | `D` |

## Handoff Templates

### PM To Builder

```text
Task:
Owned files:
Do:
Do not:
Acceptance criteria:
Verification expected:
Dependencies:
```

### Builder To Tester

```text
Changed files:
Behavior changed:
How to test:
Risk areas:
```

### Tester To Reporter

```text
Checks run:
Passed:
Failed:
Not run:
Residual risk:
```

## AGENTS.md Vs Skills Vs AgentHub

Use `AGENTS.md` for stable project rules:

- Coding conventions.
- Required tests.
- Output format.
- Safety rules such as "read before edit".

Use Skills for reusable procedures:

- Repeated multi-agent workflow.
- Standard review process.
- Project-specific deployment or release procedure.

Use AgentHub for coordination runtime:

- Message routing.
- ACKs and traces.
- Progress board.
- File locks.
- Multi-window agent execution.
