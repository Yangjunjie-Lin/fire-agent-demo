from tests.stages.safety.checker.conftest import build_payload

from fire_agent_demo.runtime.stages.safety.hitl.service import run_human_in_the_loop
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_conditional_approval_is_not_releasable_before_hitl() -> None:
    result = run_safety_checker(build_payload(requires_confirmation=True))
    assert result["decision_status"] == "approved_with_confirmation"
    assert result["safety_approved_actions"] == []
    assert result["conditionally_approved_actions"]
    assert result["hitl_pending_actions"]
    assert result["releasable_actions"] == []
    assert result["release_constraints"]["releasable_state"] == "not_yet_releasable"


def test_hitl_cannot_restore_hard_blocked_action() -> None:
    payload = build_payload(critical=True)
    payload["proof_carrying_supports"][0]["support_status"] = "contradicted"
    payload["escp_decision"]["proof_carrying_supports"][0]["support_status"] = (
        "contradicted"
    )
    safety = run_safety_checker(payload)
    hitl = run_human_in_the_loop(safety, human_responses={"CONFIRM_ROUTE": True})
    assert safety["decision_status"] == "blocked"
    assert safety["approved_candidate_actions"] == []
    assert hitl["operator_decision"]["final_response_allowed"] is False
