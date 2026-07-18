from fire_agent_demo.runtime.stages.decision.escp.plan_verifier import verify_plan
from fire_agent_demo.runtime.stages.context.evidence.retrieval.typed_graph import validate_typed_graph_schema

from .test_complete_action_centered_graph import graph_fixture


def test_constraint_confirmation_action_path_is_structured_and_pending_is_not_positive():
    graph = graph_fixture("pending")
    types = {item["node_id"]: item["node_type"] for item in graph["graph_nodes"]}
    paths = [item for item in graph["graph_paths"] if [types[node] for node in item["node_ids"]] == ["Constraint", "Confirmation", "Action"]]
    assert paths and all(item["path_status"] == "awaiting_confirmation" for item in paths)
    assert validate_typed_graph_schema(graph) == []


def test_pending_confirmation_prevents_operational_action_verification_but_completed_allows_it():
    plan = {"ordered_action_ids": ["ACT_POWER"], "dependencies": []}
    action = {"action_id": "ACT_POWER", "requires_human_confirmation": True}
    support = {"action_id": "ACT_POWER", "support_status": "verified", "support_score": 1.0, "verification_errors": [], "state_ids": [], "precondition_checks": []}
    pending_registry = {"states": [], "confirmations": [{"confirmation_id": "CONF", "status": "pending", "completed": False}]}
    pending = verify_plan(plan, supports=[support], action_catalog=[action], registry=pending_registry, mandatory_action_ids=[], forbidden_action_ids=[], blocked_action_ids=[], mandatory_confirmation_ids=["CONF"])
    assert pending["plan_valid"] is False
    assert pending["unconfirmed_action_ids"] == ["ACT_POWER"]
    completed_registry = {"states": [], "confirmations": [{"confirmation_id": "CONF", "status": "confirmed", "completed": True}]}
    completed = verify_plan(plan, supports=[support], action_catalog=[action], registry=completed_registry, mandatory_action_ids=[], forbidden_action_ids=[], blocked_action_ids=[], mandatory_confirmation_ids=["CONF"])
    assert completed["plan_valid"] is True
    assert completed["unconfirmed_action_ids"] == []
