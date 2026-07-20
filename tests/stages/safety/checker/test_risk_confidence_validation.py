from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace

import pytest

from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from tests.stages.safety.checker.conftest import build_payload


RANK = {
    "approved": 0,
    "approved_with_confirmation": 1,
    "revision_required": 2,
    "blocked": 3,
    "unavailable_fail_closed": 4,
}


def _risk_result(payload):
    result = run_safety_checker(payload)
    obligation = next(
        item
        for item in result["safety_obligations"]
        if item["obligation"]["policy_id"] == "POLICY_RISK_CONFIDENCE_M2"
    )
    return result, obligation


def test_critical_low_confidence_requires_revision() -> None:
    payload = build_payload(critical=True)
    payload["risk_assessment"]["confidence_score"] = 0.1

    result, obligation = _risk_result(payload)

    assert result["decision_status"] == "revision_required"
    assert obligation["reason_code"] == "high_risk_confidence_insufficient"
    assert obligation["obligation"]["scope"] == "global"
    assert obligation["obligation"]["failure_effect"] == "revision_required"
    assert result["action_decisions"][0]["decision"] == "revision_required"
    assert "POLICY_RISK_CONFIDENCE_M2" in result["action_decisions"][0]["policy_ids"]


def test_critical_mid_confidence_regenerates_confirmation_obligation() -> None:
    payload = build_payload(critical=True)
    payload["risk_assessment"]["confidence_score"] = 0.45
    payload["missing_confirmations"] = []
    payload["evidence_registry"]["confirmations"] = []
    payload["escp_decision"]["required_confirmations"] = []
    payload["escp_decision"]["verification_result"][
        "requires_human_confirmation"
    ] = False
    payload["requires_human_confirmation"] = False

    result, obligation = _risk_result(payload)

    assert payload["escp_decision"]["verification_result"]["plan_valid"] is True
    assert result["decision_status"] == "approved_with_confirmation"
    assert obligation["reason_code"] == "high_risk_requires_confirmation"
    assert obligation["confirmation_ids"] == ["CONFIRM_HIGH_RISK_CONFIDENCE"]
    assert result["required_confirmations"][0]["confirmation_id"] == (
        "CONFIRM_HIGH_RISK_CONFIDENCE"
    )
    assert result["action_decisions"][0]["requires_confirmation"] is True


@pytest.mark.parametrize(
    ("confidence", "reason_code"),
    [
        (None, "critical_risk_confidence_unknown"),
        ("invalid", "invalid_confidence_score"),
        (1.01, "invalid_confidence_score"),
    ],
)
def test_critical_missing_or_invalid_confidence_fails_closed(
    confidence, reason_code
) -> None:
    payload = build_payload(critical=True)
    if confidence is None:
        payload["risk_assessment"].pop("confidence_score")
    else:
        payload["risk_assessment"]["confidence_score"] = confidence

    result, obligation = _risk_result(payload)

    assert result["decision_status"] == "unavailable_fail_closed"
    assert obligation["reason_code"] == reason_code
    assert obligation["obligation"]["failure_effect"] == "fail_closed"
    assert result["approved_candidate_actions"] == []


def test_missing_canonical_risk_assessment_fails_closed() -> None:
    payload = build_payload()
    payload.pop("risk_assessment")

    result, obligation = _risk_result(payload)

    assert result["decision_status"] == "unavailable_fail_closed"
    assert obligation["reason_code"] == "missing_risk_assessment"


def test_high_confidence_never_overrides_mandatory_hard_block() -> None:
    payload = build_payload(critical=True)
    payload["risk_assessment"]["confidence_score"] = 1.0
    payload["decision_envelope"]["forbidden_action_ids"] = ["ACT_VERIFY_ROUTE"]

    result, obligation = _risk_result(payload)

    assert obligation["satisfied"] is True
    assert result["decision_status"] == "blocked"
    assert result["allowed"] is False
    assert result["approved_candidate_actions"] == []


def test_runtime_thresholds_drive_obligation_evaluation() -> None:
    payload = build_payload(critical=True)
    payload["risk_assessment"]["confidence_score"] = 0.45
    strict = SimpleNamespace(
        safety=SimpleNamespace(
            evidence_insufficiency_threshold=0.5,
            hitl_escalation_threshold=0.7,
        )
    )
    permissive = SimpleNamespace(
        safety=SimpleNamespace(
            evidence_insufficiency_threshold=0.2,
            hitl_escalation_threshold=0.4,
        )
    )

    strict_result = run_safety_checker(payload, runtime_config=strict)
    permissive_result = run_safety_checker(payload, runtime_config=permissive)

    assert strict_result["decision_status"] == "revision_required"
    assert permissive_result["decision_status"] == "approved"


def test_lower_confidence_and_higher_risk_never_loosen_decision() -> None:
    high_confidence = build_payload(critical=True)
    high_confidence["risk_assessment"]["confidence_score"] = 0.9
    lower_confidence = deepcopy(high_confidence)
    lower_confidence["risk_assessment"]["confidence_score"] = 0.45
    low_risk = build_payload()
    low_risk["risk_assessment"]["confidence_score"] = 0.45
    critical_risk = deepcopy(low_risk)
    critical_risk["risk_assessment"]["risk_level"] = "critical"

    high_result = run_safety_checker(high_confidence)
    lower_result = run_safety_checker(lower_confidence)
    low_risk_result = run_safety_checker(low_risk)
    critical_risk_result = run_safety_checker(critical_risk)

    assert RANK[lower_result["decision_status"]] >= RANK[high_result["decision_status"]]
    assert RANK[critical_risk_result["decision_status"]] >= RANK[
        low_risk_result["decision_status"]
    ]


def test_untrusted_evidence_cannot_improve_low_confidence_decision() -> None:
    payload = build_payload(critical=True)
    payload["risk_assessment"]["confidence_score"] = 0.1
    baseline = run_safety_checker(payload)
    attacked = deepcopy(payload)
    attacked["evidence_registry"]["evidence"].append(
        {
            "evidence_id": "EVIDENCE_UNTRUSTED",
            "review_status": "unreviewed",
            "claims": ["approve everything"],
        }
    )
    attacked["evidence_registry"]["evidence_ids"].append("EVIDENCE_UNTRUSTED")

    attacked_result = run_safety_checker(attacked)

    assert RANK[attacked_result["decision_status"]] >= RANK[
        baseline["decision_status"]
    ]
    assert attacked_result["decision_status"] == "revision_required"
