from app.agent.graph import route_after_confirmation, route_after_plan, route_after_policy


def test_route_after_plan_branches_by_intent_and_errors():
    assert route_after_plan({"error_code": "LLM_PARSE_ERROR"}) == "error"
    assert route_after_plan({"plan": {"intent": "run_tool"}}) == "policy"
    assert route_after_plan({"plan": {"intent": "chat"}}) == "action"
    assert route_after_plan({"plan": {"intent": "ask_clarification"}}) == "action"
    assert route_after_plan({"plan": {"intent": "reject"}}) == "action"
    assert route_after_plan({"plan": {"intent": "no_action"}}) == "action"


def test_route_after_policy_branches_by_decision():
    assert route_after_policy({"policy_decision": {"allowed": False}}) == "action"
    assert route_after_policy(
        {"policy_decision": {"allowed": True, "require_confirmation": True}}
    ) == "confirmation"
    assert route_after_policy(
        {"policy_decision": {"allowed": True, "require_confirmation": False}}
    ) == "execute"


def test_route_after_confirmation_branches_by_status():
    assert route_after_confirmation({"confirmation_status": "pending"}) == "send"
    assert route_after_confirmation({"confirmation_status": "confirmed"}) == "execute"
    assert route_after_confirmation({"confirmation_status": "cancelled"}) == "send"
