# Decision Model

Use the lightest workflow that can handle the risk.

## Task Classification

### Single-Agent

Use one agent when all are true:

- The change is localized to one small area.
- The user request is clear.
- Tests or verification are straightforward.
- There is little risk of cross-module regression.

Pattern:

```text
read -> implement -> verify -> report
```

Do not start AgentHub for this class unless the user explicitly asks.

### Light Multi-Agent

Use 3 roles when the task is moderate or uncertain:

- Codebase context is not obvious.
- There are several candidate files or dependencies.
- The change is not large enough to justify full orchestration.
- Independent verification is useful.

Pattern:

```text
Explorer -> Builder -> Tester
```

Use Codex-native subagents when available and explicitly appropriate. Keep file ownership clear.

### Full Lifecycle

Use 5 roles when the task is complex:

- Cross-module feature or refactor.
- Ambiguous requirements.
- Architecture, migration, security, performance, or data model risk.
- Multiple deliverables: code, tests, docs, deployment notes.

Pattern:

```text
Explorer -> PM -> Builder -> Tester -> Reporter
```

Require acceptance criteria before implementation.

### AgentHub-Managed

Use AgentHub when the workflow needs infrastructure support:

- Multiple persistent agent windows.
- Reliable message routing and ACKs.
- Traceable task state.
- File locks to prevent write conflicts.
- Progress board and long-running status.
- Explicit `MAIN/A/B/C/D` collaboration.

Pattern:

```text
team analyze -> team design -> confirm -> team run -> board/trace -> aggregate
```

## Escalation Rules

Escalate from single-agent to multi-agent when:

- More context discovery is needed before a safe implementation.
- A separate verification perspective is likely to catch real bugs.
- Work can be split into disjoint ownership areas.

Escalate from Codex-native subagents to AgentHub when:

- Coordination itself becomes stateful.
- Multiple agents need to exchange structured messages.
- File conflicts are likely.
- You need durable progress visibility across a long task.

De-escalate when:

- The task is a one-file edit.
- The plan is already obvious.
- Spawning agents or starting AgentHub costs more time than the work.
- The user asked for a direct answer or quick fix.

## Output Expectations

Every workflow should end with:

- What changed or what was concluded.
- How it was verified.
- Any unresolved risks or assumptions.
- Concrete next step only when it materially helps.
