import json

from fire_agent_demo.agent.safety.assurance import verify_assurance_certificate
from fire_agent_demo.agent.safety_checker import run_safety_checker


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
