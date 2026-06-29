from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agent.checkpoints import build_checkpointer
from app.agent.nodes import AgentNodes
from app.agent.state import AgentState
from app.core.config import Settings


def _plan_intent(state: dict[str, Any]) -> str | None:
    plan = state.get("plan")
    if plan is None:
        return None
    if isinstance(plan, dict):
        return plan.get("intent")
    return getattr(plan, "intent", None)


def route_after_plan(state: dict[str, Any]) -> str:
    if state.get("error_code"):
        return "error"
    intent = _plan_intent(state)
    if intent == "run_tool":
        return "policy"
    return "action"


def route_after_policy(state: dict[str, Any]) -> str:
    decision = state.get("policy_decision")
    if decision is None:
        return "action"
    allowed = decision.get("allowed") if isinstance(decision, dict) else decision.allowed
    require_confirmation = (
        decision.get("require_confirmation")
        if isinstance(decision, dict)
        else decision.require_confirmation
    )
    if not allowed:
        return "action"
    if require_confirmation:
        return "confirmation"
    return "execute"


def route_after_confirmation(state: dict[str, Any]) -> str:
    status = state.get("confirmation_status")
    if status == "confirmed":
        return "execute"
    return "send"


class AgentGraphFactory:
    def __init__(self, *, settings: Settings, nodes: AgentNodes) -> None:
        self.settings = settings
        self.nodes = nodes

    def compile(self):
        graph = StateGraph(AgentState)
        graph.add_node("load_context_node", self.nodes.load_context_node)
        graph.add_node("plan_node", self.nodes.plan_node)
        graph.add_node("policy_node", self.nodes.policy_node)
        graph.add_node("confirmation_node", self.nodes.confirmation_node)
        graph.add_node("execute_tool_node", self.nodes.execute_tool_node)
        graph.add_node("summarize_node", self.nodes.summarize_node)
        graph.add_node("decide_actions_node", self.nodes.decide_actions_node)
        graph.add_node("send_actions_node", self.nodes.send_actions_node)
        graph.add_node("audit_node", self.nodes.audit_node)
        graph.add_node("error_node", self.nodes.error_node)

        graph.add_edge(START, "load_context_node")
        graph.add_edge("load_context_node", "plan_node")
        graph.add_conditional_edges(
            "plan_node",
            route_after_plan,
            {
                "policy": "policy_node",
                "action": "decide_actions_node",
                "error": "error_node",
            },
        )
        graph.add_conditional_edges(
            "policy_node",
            route_after_policy,
            {
                "action": "decide_actions_node",
                "confirmation": "confirmation_node",
                "execute": "execute_tool_node",
            },
        )
        graph.add_conditional_edges(
            "confirmation_node",
            route_after_confirmation,
            {
                "send": "send_actions_node",
                "execute": "execute_tool_node",
            },
        )
        graph.add_edge("execute_tool_node", "summarize_node")
        graph.add_edge("summarize_node", "decide_actions_node")
        graph.add_edge("decide_actions_node", "send_actions_node")
        graph.add_edge("send_actions_node", "audit_node")
        graph.add_edge("error_node", "audit_node")
        graph.add_edge("audit_node", END)
        return graph.compile(checkpointer=build_checkpointer(self.settings))
