"""Machine-verifiable audit certificate generation, not formal proof."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    PolicyBundle,
    RepairRequest,
    SafetyAssuranceCertificate,
    ValidatedSafetyInput,
)
from fire_agent_demo.runtime.stages.safety.checker.serialization import (
    canonical_safety_input_projection,
    canonical_sha256,
    normalize_unordered_safety_collections,
    unsafe_input_fingerprint_value,
)


CERTIFICATE_SCHEMA_VERSION = "safety-assurance-certificate-v1"


def build_assurance_certificate(
    *,
    decision_payload: dict[str, Any],
    validated: ValidatedSafetyInput | None,
    original_payload: dict[str, Any],
    policy_bundle: PolicyBundle,
    results: list[ObligationResult],
    repair_requests: tuple[RepairRequest, ...],
) -> SafetyAssuranceCertificate:
    source_input = validated.source_input if validated is not None else original_payload
    escp = validated.escp if validated is not None else {}
    evidence = validated.evidence_registry if validated is not None else {}
    risk = validated.risk_assessment if validated is not None else {}
    decision_sha = canonical_sha256(decision_payload)
    fingerprint_input = (
        normalize_unordered_safety_collections(source_input)
        if validated is not None
        else unsafe_input_fingerprint_value(source_input)
    )
    input_sha = canonical_sha256(fingerprint_input)
    escp_sha = canonical_sha256(normalize_unordered_safety_collections(escp))
    evidence_sha = canonical_sha256(normalize_unordered_safety_collections(evidence))
    risk_sha = canonical_sha256(risk)
    certificate_seed = {
        "schema": CERTIFICATE_SCHEMA_VERSION,
        "policy": policy_bundle.sha256,
        "input": input_sha,
        "escp": escp_sha,
        "evidence": evidence_sha,
        "risk": risk_sha,
        "decision": decision_sha,
    }
    failed = [item for item in results if not item.satisfied]
    return SafetyAssuranceCertificate(
        certificate_schema_version=CERTIFICATE_SCHEMA_VERSION,
        certificate_id="CERT_" + canonical_sha256(certificate_seed)[:24].upper(),
        policy_bundle_id=policy_bundle.bundle_id,
        policy_bundle_sha256=policy_bundle.sha256,
        input_sha256=input_sha,
        escp_result_sha256=escp_sha,
        evidence_registry_sha256=evidence_sha,
        risk_assessment_sha256=risk_sha,
        decision_sha256=decision_sha,
        evaluated_action_ids=tuple(
            sorted(
                {
                    str(item.get("action_id") or "")
                    for item in (
                        validated.selected_actions
                        if validated is not None
                        else ()
                    )
                }
            )
        ),
        satisfied_obligation_ids=tuple(
            sorted(item.obligation.obligation_id for item in results if item.satisfied)
        ),
        failed_obligation_ids=tuple(
            sorted(item.obligation.obligation_id for item in failed)
        ),
        hard_block_policy_ids=tuple(
            sorted(
                {
                    item.obligation.policy_id
                    for item in failed
                    if item.obligation.failure_effect is FailureEffect.HARD_BLOCK
                }
            )
        ),
        required_confirmation_ids=tuple(
            sorted({value for item in results for value in item.confirmation_ids})
        ),
        repair_request_ids=tuple(item.repair_request_id for item in repair_requests),
        deterministic=True,
        real_world_execution_allowed=False,
        generated_at_policy=policy_bundle.generated_at_policy,
        audit_metadata={
            "evaluation_time": validated.evaluation_time if validated is not None else None,
            "wall_clock_timestamp_in_content_hash": False,
            "certificate_claim": "deterministic_audit_certificate_not_formal_proof",
            "cryptographic_signature": False,
            "formal_proof": False,
            "production_certification": False,
        },
    )


def verify_assurance_certificate(decision: dict[str, Any]) -> bool:
    certificate = decision.get("assurance_certificate")
    if not isinstance(certificate, dict):
        return False
    unsigned = dict(decision)
    unsigned.pop("assurance_certificate", None)
    expected_decision_hash = canonical_sha256(unsigned)
    if certificate.get("decision_sha256") != expected_decision_hash:
        return False
    seed = {
        "schema": certificate.get("certificate_schema_version"),
        "policy": certificate.get("policy_bundle_sha256"),
        "input": certificate.get("input_sha256"),
        "escp": certificate.get("escp_result_sha256"),
        "evidence": certificate.get("evidence_registry_sha256"),
        "risk": certificate.get("risk_assessment_sha256"),
        "decision": certificate.get("decision_sha256"),
    }
    expected_id = "CERT_" + canonical_sha256(seed)[:24].upper()
    return (
        certificate.get("certificate_id") == expected_id
        and certificate.get("deterministic") is True
        and certificate.get("real_world_execution_allowed") is False
    )


def verify_assurance_certificate_with_context(
    decision: dict[str, Any],
    *,
    original_input: dict[str, Any],
    escp_result: dict[str, Any],
    evidence_registry: dict[str, Any],
    risk_assessment: dict[str, Any],
    policy_bundle: PolicyBundle | dict[str, Any],
) -> bool:
    """Verify every bound context hash; this is not signature verification."""

    if not verify_assurance_certificate(decision):
        return False
    certificate = decision["assurance_certificate"]
    if isinstance(policy_bundle, PolicyBundle):
        policy_sha = policy_bundle.sha256
    elif isinstance(policy_bundle, dict):
        policy_sha = canonical_sha256(policy_bundle)
    else:
        return False

    canonical_authority = (
        decision.get("action_authority_source") == "escp_verified_selected_actions"
    )
    input_fingerprint = (
        normalize_unordered_safety_collections(
            canonical_safety_input_projection(original_input)
        )
        if canonical_authority
        else unsafe_input_fingerprint_value(original_input)
    )
    expected = {
        "policy_bundle_sha256": policy_sha,
        "input_sha256": canonical_sha256(input_fingerprint),
        "escp_result_sha256": canonical_sha256(
            normalize_unordered_safety_collections(escp_result)
        ),
        "evidence_registry_sha256": canonical_sha256(
            normalize_unordered_safety_collections(evidence_registry)
        ),
        "risk_assessment_sha256": canonical_sha256(risk_assessment),
    }
    return all(certificate.get(key) == value for key, value in expected.items())


__all__ = [
    "CERTIFICATE_SCHEMA_VERSION",
    "build_assurance_certificate",
    "verify_assurance_certificate",
    "verify_assurance_certificate_with_context",
]
