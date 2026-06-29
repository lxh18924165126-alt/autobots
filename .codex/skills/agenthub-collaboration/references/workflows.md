# AgentHub Workflows

## Universal Smart Flow

Start every substantial task with:

```text
classify complexity -> choose mode -> explore -> plan -> confirm if needed -> implement -> verify -> report
```

Mode selection:

- Small: one agent.
- Moderate: Explorer -> Builder -> Tester.
- Complex: Explorer -> PM -> Builder -> Tester -> Reporter.
- Long-running or message-heavy: AgentHub-managed `MAIN/A/B/C/D`.

## Parallel Code Review

Use when `MAIN` has produced code or a design and wants multiple perspectives.

1. `MAIN` sends a review request to `A,B,C,D`.
2. Members review in parallel with assigned focus areas.
3. Members respond with `report` or `done`.
4. `MAIN` consolidates feedback.
5. `MAIN` fixes or delegates fixes.
6. `MAIN` sends verify requests if needed.

Command pattern:

```bash
team review --from MAIN --to A,B,C,D --task REVIEW-001 \
  --file docs/design.md \
  --focus func,perf,security,docs \
  --review-deadline 3600
```

Suggested role focus:

- `A`: UX, frontend behavior, user workflow.
- `B`: API, service logic, error handling.
- `C`: schema, data flow, migrations.
- `D`: tests, docs, deployment, edge cases.

## Feature Development

Use when implementing a medium or complex feature.

1. Analyze project impact:
   `team analyze --path . --feature "OAuth 登录"`
2. Generate design:
   `team design --requirement "OAuth 登录" --existing`
3. Ask the user to approve design when scope or behavior is non-trivial.
4. Preview plan:
   `team run --task "OAuth 登录" --design-approved --dry-run`
5. Assign by domain:
   - `A`: frontend login page and states.
   - `B`: OAuth endpoints and callbacks.
   - `C`: user/session model updates.
   - `D`: tests, docs, deployment notes.
6. Use locks for overlapping files.
7. Use notifications for contract changes.
8. Aggregate and verify.

If using Codex-native subagents instead of AgentHub, use:

```text
Explorer: find files, dependencies, risks
PM: define acceptance criteria and file ownership
Builder: implement
Tester: verify
Reporter: summarize
```

## Documentation Generation

Use when writing or refreshing documentation.

1. `MAIN` outlines target document structure.
2. Assign independent sections to members.
3. Members write or review sections.
4. Cross-review for consistency.
5. `MAIN` finalizes terminology, examples, and ordering.

Example split:

- `A`: overview and quick start.
- `B`: authentication/API endpoints.
- `C`: data model and query examples.
- `D`: error handling, operations, deployment, testing.

## Bug Investigation

Use when root cause is unclear or spans layers.

1. `MAIN` describes reproduction steps, expected behavior, actual behavior, logs, and suspected files.
2. Split investigation:
   - `A`: client behavior and UI inputs.
   - `B`: backend stack trace and recent logic changes.
   - `C`: data shape, migrations, seed data, query behavior.
   - `D`: tests, regressions, deployment/config.
3. Members report evidence and likely root cause.
4. `MAIN` selects or assigns fix.
5. Verify with targeted tests and reproduction.

Use `team trace` if investigation messages or reports are missing.

## Architecture Design

Use when the user asks for a system design or major restructuring.

1. `MAIN` creates the design question and constraints.
2. Members research or evaluate independent dimensions.
3. `MAIN` consolidates tradeoffs into one design.
4. Members review the proposed design.
5. `MAIN` resolves disagreements and produces final plan.

Example split:

- `A`: user flows, frontend boundaries, client integration.
- `B`: service boundaries, API contracts, auth.
- `C`: data ownership, consistency, migration path.
- `D`: deployment, observability, testing, rollout.

## Reusable Skill Hardening

Use when a workflow repeats and should become a Skill.

1. Put durable project rules in `AGENTS.md`.
2. Put role or subagent configuration in `.codex/agents/` or the relevant agent setup.
3. Put reusable procedure in `skills/<skill-name>/SKILL.md`.
4. Keep `SKILL.md` concise; move command details and examples to `references/`.
5. Validate with the skill validator.
6. Run a realistic task through the skill and revise unclear handoffs.

Skill contents should answer:

- When should it trigger?
- Which workflow mode should be used?
- Which roles are involved?
- What are the acceptance criteria?
- What commands or protocols are required?
- What should the final report include?

## Completion Checklist

Before considering an AgentHub-managed task complete:

- `team board` shows no blocked subtasks.
- `team trace --task TASK-ID` shows expected reports, done messages, or failures.
- File locks are released.
- Interface changes were broadcast with `team notify`.
- `MAIN` has aggregated results and run relevant tests or checks.
- The final user response summarizes implemented work, verification, and unresolved risks.
