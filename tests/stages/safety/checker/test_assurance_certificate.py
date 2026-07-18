import json
from copy import deepcopy

import pytest
import yaml

from fire_agent_demo.runtime.stages.safety.checker.assurance import (
    verify_assurance_certificate,
    verify_assurance_certificate_with_context,
)
from fire_agent_demo.runtime.stages.safety.checker.policy import DEFAULT_POLICY_PATH, load_policy_bundle
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


def test_certificate_verifies_and_contains_no_secret(safe_payload) -> None:
    safe_payload["api_key"] = "SHOULD_NOT_APPEAR"
    safe_payload["evidence_registry"]["secret_token"] = "ALSO_HIDDEN"
    result = run_safety_checker(safe_payload)
    assert verify_assurance_certificate(result) is True
    encoded = json.dumps(result["assurance_certificate"], sort_keys=True)
    assert "SHOULD_NOT_APPEAR" not in encoded
    assert "ALSO_HIDDEN" not in encoded
    assert result["assurance_certificate"]["audit_metadata"]["certificate_claim"] == (
        "deterministic_audit_certificate_not_formal_proof"
    )


def test_certificate_detects_decision_tampering(safe_payload) -> None:
    result = run_safety_checker(safe_payload)
    result["allowed"] = False
    assert verify_assurance_certificate(result) is False


def _context(safe_payload):
    return {
        "original_input": safe_payload,
        "escp_result": safe_payload["escp_decision"],
        "evidence_registry": safe_payload["evidence_registry"],
        "risk_assessment": safe_payload["risk_assessment"],
        "policy_bundle": load_policy_bundle(),
    }


def test_certificate_full_context_verifies(safe_payload) -> None:
    result = run_safety_checker(safe_payload)

    assert verify_assurance_certificate_with_context(
        result, **_context(safe_payload)
    )


@pytest.mark.parametrize(
    "tamper",
    [
        "original_input",
        "escp_selected_plan",
        "evidence_registry",
        "risk_assessment",
        "policy_bundle",
        "decision",
        "certificate_id",
    ],
)
def test_certificate_full_context_detects_each_tamper(safe_payload, tamper) -> None:
    result = run_safety_checker(safe_payload)
    decision = deepcopy(result)
    context = {key: deepcopy(value) for key, value in _context(safe_payload).items()}
    if tamper == "original_input":
        context["original_input"]["candidate_actions"][0]["title"] = "tampered"
    elif tamper == "escp_selected_plan":
        context["escp_result"]["selected_plan_id"] = "PLAN_TAMPERED"
    elif tamper == "evidence_registry":
        context["evidence_registry"]["rules"][0]["review_status"] = "tampered"
    elif tamper == "risk_assessment":
        context["risk_assessment"]["confidence_score"] = 0.8
    elif tamper == "policy_bundle":
        policy = yaml.safe_load(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))
        policy["policy_version"] = "1.0.1"
        context["policy_bundle"] = policy
    elif tamper == "decision":
        decision["allowed"] = not decision["allowed"]
    else:
        decision["assurance_certificate"]["certificate_id"] = (
            "CERT_" + "0" * 24
        )

    assert not verify_assurance_certificate_with_context(decision, **context)
