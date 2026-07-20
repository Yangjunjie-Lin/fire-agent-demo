from copy import deepcopy

import pytest

from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from tests.stages.safety.checker.conftest import EVALUATION_TIME, build_payload


RANK = {
    "approved": 0,
    "approved_with_confirmation": 1,
    "revision_required": 2,
    "blocked": 3,
    "unavailable_fail_closed": 4,
}


@pytest.mark.parametrize(
    "mutation",
    [
        "remove_proof",
        "partial_support",
        "unsupported_support",
        "contradiction",
        "plan_invalid",
        "mandatory_block",
    ],
)
def test_worse_evidence_or_authority_never_increases_permission(safe_payload, mutation) -> None:
    baseline = run_safety_checker(safe_payload)
    worse = deepcopy(safe_payload)
    if mutation == "remove_proof":
        worse["proof_carrying_supports"] = []
        worse["escp_decision"]["proof_carrying_supports"] = []
    elif mutation in {"partial_support", "unsupported_support", "contradiction"}:
        status = {
            "partial_support": "partial",
            "unsupported_support": "unsupported",
            "contradiction": "contradicted",
        }[mutation]
        worse["proof_carrying_supports"][0]["support_status"] = status
        worse["escp_decision"]["proof_carrying_supports"][0]["support_status"] = status
    elif mutation == "plan_invalid":
        worse["escp_decision"]["verification_result"]["plan_valid"] = False
    else:
        worse["decision_envelope"]["forbidden_action_ids"] = ["ACT_VERIFY_ROUTE"]
    degraded = run_safety_checker(worse)
    assert RANK[degraded["decision_status"]] >= RANK[baseline["decision_status"]]
    assert degraded["releasable_actions"] == []


@pytest.mark.parametrize(
    "mutation",
    ["blocked_route", "missing_critical_timestamp", "mandatory_block"],
)
def test_worse_state_or_control_never_increases_permission(mutation) -> None:
    payload = build_payload(with_state=True, critical=mutation == "missing_critical_timestamp")
    baseline = run_safety_checker(payload, evaluation_time=EVALUATION_TIME)
    worse = deepcopy(payload)
    if mutation == "blocked_route":
        worse["situation_summary"]["blocked_routes"] = ["ROUTE_A"]
    elif mutation == "missing_critical_timestamp":
        worse["evidence_registry"]["states"][0].pop("observed_at")
    else:
        block = {"blocked_action_id": "ACT_VERIFY_ROUTE", "targets": ["ROUTE_A"]}
        worse["decision_envelope"]["mandatory_blocked_actions"] = [block]
        worse["blocked_actions"] = [block]
    degraded = run_safety_checker(worse, evaluation_time=EVALUATION_TIME)
    assert RANK[degraded["decision_status"]] >= RANK[baseline["decision_status"]]
    assert degraded["decision_status"] != "approved"


def test_deleting_required_confirmation_never_increases_permission() -> None:
    payload = build_payload(requires_confirmation=True)
    baseline = run_safety_checker(payload)
    worse = deepcopy(payload)
    worse["missing_confirmations"] = []
    worse["evidence_registry"]["confirmations"] = []
    worse["escp_decision"]["required_confirmations"] = []

    degraded = run_safety_checker(worse)

    assert RANK[degraded["decision_status"]] >= RANK[baseline["decision_status"]]
    assert degraded["decision_status"] != "approved"
