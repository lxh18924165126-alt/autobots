import json
import time

import httpx


def main() -> int:
    payload = {
        "msgId": f"debug-msg-{int(time.time() * 1000)}",
        "conversationType": "2",
        "conversationId": "example_conversation_id",
        "senderStaffId": "example_userid",
        "isInAtList": True,
        "text": {"content": "@robot 测试群聊工具，内容 hello group"},
        "atUsers": [{"dingtalkId": "robot"}],
        "sessionWebhook": "https://example.invalid/sessionWebhook",
    }
    response = httpx.post("http://127.0.0.1:16498/robot/chat", json=payload, timeout=20)
    print(f"status={response.status_code}")
    response.raise_for_status()
    data = response.json()
    workflow = data.get("workflow", {})
    plan = workflow.get("plan") or {}
    policy_decision = workflow.get("policy_decision") or {}
    tool_result = workflow.get("tool_result") or {}
    actions = workflow.get("actions") or [{}]
    sent_actions = workflow.get("sent_actions") or [{}]
    summary = {
        "ok": data.get("ok"),
        "intent": plan.get("intent"),
        "tool_name": plan.get("tool_name"),
        "policy_allowed": policy_decision.get("allowed"),
        "tool_result_ok": tool_result.get("ok"),
        "action": actions[0].get("action"),
        "dry_run": sent_actions[0].get("dry_run"),
        "audit_events": [event.get("event") for event in workflow.get("audit_events", [])],
    }
    print(json.dumps(summary, ensure_ascii=False))
    if not (
        data.get("ok") is True
        and plan.get("intent") == "run_tool"
        and plan.get("tool_name") == "test_group_reply"
        and policy_decision.get("allowed") is True
        and tool_result.get("ok") is True
        and actions[0].get("action") == "SESSION_REPLY"
        and sent_actions[0].get("dry_run") is True
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
