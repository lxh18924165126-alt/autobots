# AgentHub Protocol Reference

## Roles

| Role | Responsibility | `from` |
| --- | --- | --- |
| `MAIN` | coordinator, document author, scheduler, reviewer, integrator | `MAIN` |
| `A` | member agent, usually frontend/UI | `A` |
| `B` | member agent, usually backend/API | `B` |
| `C` | member agent, usually database/data | `C` |
| `D` | member agent, usually support/tests/docs/DevOps | `D` |

Members route questions through `MAIN`; members do not coordinate directly with each other.

## Message Fields

Required fields:

```json
{
  "v": 1,
  "session": "sess-8f3c",
  "epoch": 1,
  "seq": 101,
  "id": "MAIN-1-101",
  "agent_instance": "MAIN-aaaa",
  "from": "MAIN",
  "to": "A",
  "type": "ask",
  "ts": 1710000000
}
```

Recommended fields:

```json
{
  "task_id": "DOC-20240318-0001",
  "action": "review",
  "owner": "MAIN",
  "deadline": 1710003600,
  "corr": "MAIN-1-101",
  "ttl_ms": 600000
}
```

Rules:

- `body` is a single-line string.
- Default `body_encoding` is `json`; body should parse to a JSON object.
- Use `body_ref` for large payloads, especially above roughly 4 KB.
- `corr` points to the message being answered and is important for tracing.
- Router should own generated fields such as session, epoch, sequence, id, and timestamp when using typed CLI commands.

## Message Types And Actions

Message `type` values:

- `ask`: question, review, assignment, verification.
- `report`: feedback or structured report.
- `send`: answer or general reply.
- `done`: completion or verified state.
- `fail`: failed or blocked state.

Common `action` values:

- `review`
- `review_feedback`
- `assign`
- `clarify`
- `answer`
- `verify`
- `verified`

Failure reasons:

- `queue_full`
- `invalid_format`
- `not_authorized`
- `task_cancelled`
- `deadline_exceeded`
- `missing_dependency`

Issue categories:

- `func`
- `perf`
- `ux`
- `security`
- `docs`

Severity values:

- `high`
- `medium`
- `low`

## Deadlines

- Review requests use `review_deadline` inside `body`.
- Assignments use outer `deadline`.
- Clarify and verify messages usually do not need deadlines.
- CLI deadline parsing accepts relative seconds for small values, absolute seconds for 10-digit values, and absolute milliseconds for 13-digit values.

## Review Request

`MAIN -> A/B/C/D`

```json
{
  "from": "MAIN",
  "to": "A,B,C,D",
  "type": "ask",
  "action": "review",
  "task_id": "DOC-001",
  "owner": "MAIN",
  "body": "{\"doc_path\":\"docs/design.md\",\"focus\":[\"func\",\"security\"],\"reviewers\":[\"A\",\"B\",\"C\",\"D\"],\"review_deadline\":1710003600}"
}
```

Consistency rule: outer `to` and `body.reviewers` must match.

## Review Feedback

`Member -> MAIN`

```json
{
  "from": "A",
  "to": "MAIN",
  "type": "report",
  "action": "review_feedback",
  "task_id": "DOC-001",
  "corr": "MAIN-1-101",
  "body": "{\"doc_path\":\"docs/design.md\",\"has_issues\":true,\"issue_count\":1,\"issues\":[{\"code_path\":\"src/router.py\",\"doc_path\":\"docs/design.md#3.4\",\"issue\":\"ACK stage semantics are inconsistent\",\"category\":\"func\",\"severity\":\"high\",\"suggested_fix\":\"Clarify delivered vs accepted\"}],\"summary\":\"1 high\",\"questions\":[]}"
}
```

No-issue response can be:

```json
{
  "from": "A",
  "to": "MAIN",
  "type": "done",
  "task_id": "DOC-001",
  "corr": "MAIN-1-101",
  "body": "{\"status\":\"no_issues\"}"
}
```

## Verify

`MAIN -> Member`

```json
{
  "from": "MAIN",
  "to": "A",
  "type": "ask",
  "action": "verify",
  "task_id": "DOC-001",
  "body": "{\"doc_path\":\"docs/design.md\",\"changes_summary\":\"Fixed 5 high issues\",\"question\":\"Any remaining issues?\"}"
}
```

Verified response:

```json
{
  "from": "A",
  "to": "MAIN",
  "type": "done",
  "action": "verified",
  "task_id": "DOC-001",
  "corr": "MAIN-1-201",
  "body": "{\"has_new_issues\":false}"
}
```

## Assign

`MAIN -> Member`

```json
{
  "from": "MAIN",
  "to": "C",
  "type": "ask",
  "action": "assign",
  "task_id": "FEAT-001-C",
  "owner": "MAIN",
  "deadline": 1690003600000,
  "body": "{\"task_type\":\"implement\",\"files\":[\"src/router.py\",\"src/state.py\"],\"success_criteria\":[\"update seq/id/corr rules\",\"add tests\"],\"dependencies\":[\"DOC-001\"]}"
}
```

## Clarify And Answer

Clarify:

```json
{
  "from": "A",
  "to": "MAIN",
  "type": "ask",
  "action": "clarify",
  "task_id": "TASK-001",
  "body": "{\"code_path\":\"src/router.py#L145\",\"question\":\"retry backoff?\",\"context\":\"current fixed 500ms\",\"expected\":\"should this be exponential?\",\"doc_path\":\"docs/design.md#L120\"}"
}
```

Answer:

```json
{
  "from": "MAIN",
  "to": "A",
  "type": "send",
  "action": "answer",
  "task_id": "TASK-001",
  "corr": "A-1-80",
  "body": "{\"answer\":\"Use exponential backoff with max 30s\",\"doc_updated\":true}"
}
```

## ACKs And Trace

ACK stages:

- `delivered`: message reached the target inbox.
- `accepted`: agent read or accepted the message.

Use trace to diagnose:

```bash
team trace --task TASK-001
team trace --id MESSAGE-ID
```

If ACKs are missing, check Router health, inbox, agent presence, and whether the agent is polling with `team listen` or `team inbox`.
