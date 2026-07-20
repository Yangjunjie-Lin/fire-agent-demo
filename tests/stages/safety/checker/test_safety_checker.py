from fire_agent_demo.runtime.stages.safety.checker.models import SafetyDecisionStatus
from fire_agent_demo.runtime.stages.safety.checker import SafetyChecker, run_safety_checker


def test_safety_checker_facade_exports_m2_service() -> None:
    assert SafetyChecker
    assert run_safety_checker
    assert SafetyDecisionStatus.APPROVED.value == "approved"


def test_non_authoritative_legacy_payload_never_approves() -> None:
    result = run_safety_checker(
        {"candidate_actions": [{"action_id": "ACT_LEGACY"}], "status": "pass"}
    )
    assert result["decision_status"] == "unavailable_fail_closed"
    assert result["approved_candidate_actions"] == []
    assert result["real_world_execution_allowed"] is False
