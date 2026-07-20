"""Deterministic final-release audit certificate (not a signature or proof)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import (
    canonical_sha256,
    normalize_unordered_safety_collections,
)
from fire_agent_demo.runtime.stages.output.final_gate.models import RELEASE_CERTIFICATE_SCHEMA_VERSION


def _certificate_id(fields: dict[str, Any]) -> str:
    return "RELCERT_" + canonical_sha256(fields)[:24].upper()


def build_release_certificate(
    *,
    decision_without_certificate: dict[str, Any],
    policy: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    risk_assessment: dict[str, Any],
    evidence_registry: dict[str, Any],
    structured_briefing: dict[str, Any],
    render_plan: dict[str, Any],
    rendered_text: str,
    user_visible_response: dict[str, Any],
) -> dict[str, Any]:
    content_units = structured_briefing.get("content_units", [])
    fields = {
        "certificate_schema_version": RELEASE_CERTIFICATE_SCHEMA_VERSION,
        "composer_policy_id": policy["policy_bundle_id"],
        "composer_policy_sha256": policy["policy_bundle_sha256"],
        "safety_result_sha256": canonical_sha256(
            normalize_unordered_safety_collections(safety_result)
        ),
        "safety_certificate_id": (
            safety_result.get("assurance_certificate", {}).get("certificate_id")
            if isinstance(safety_result.get("assurance_certificate"), dict)
            else None
        ),
        "hitl_result_sha256": canonical_sha256(
            normalize_unordered_safety_collections(hitl_result)
        ),
        "hitl_receipt_sha256": (
            hitl_result.get("hitl_release_receipt", {}).get("receipt_sha256")
            if isinstance(hitl_result.get("hitl_release_receipt"), dict)
            else structured_briefing.get("source_authority", {}).get(
                "hitl_receipt_sha256"
            )
        ),
        "risk_assessment_sha256": canonical_sha256(risk_assessment),
        "evidence_registry_sha256": canonical_sha256(
            normalize_unordered_safety_collections(evidence_registry)
        ),
        "structured_briefing_sha256": canonical_sha256(structured_briefing),
        "content_units_sha256": canonical_sha256(content_units),
        "render_plan_sha256": canonical_sha256(render_plan),
        "rendered_text_sha256": canonical_sha256(rendered_text),
        "user_visible_response_sha256": canonical_sha256(user_visible_response),
        "decision_sha256": canonical_sha256(decision_without_certificate),
        "visible_action_ids": sorted(
            str(item.get("action_id"))
            for item in user_visible_response.get("visible_actions", [])
            if isinstance(item, dict) and item.get("action_id")
        ),
        "visible_content_unit_ids": list(
            user_visible_response.get("visible_content_unit_ids", [])
        ),
        "citation_ids": sorted(
            str(item.get("citation_id"))
            for item in user_visible_response.get("citations", [])
            if isinstance(item, dict) and item.get("citation_id")
        ),
        "release_status": decision_without_certificate.get("release_status"),
        "action_briefing_released": bool(
            decision_without_certificate.get("action_briefing_released")
        ),
        "deterministic": True,
        "real_world_execution_allowed": False,
        "audit_metadata": {
            "certificate_claim": "deterministic_audit_integrity_certificate",
            "cryptographic_signature": False,
            "formal_proof": False,
            "production_certification": False,
            "wall_clock_timestamp_in_content_hash": False,
        },
    }
    return {"certificate_id": _certificate_id(fields), **fields}


def verify_release_certificate(decision: dict[str, Any]) -> bool:
    certificate = decision.get("release_certificate")
    if not isinstance(certificate, dict):
        return False
    unsigned = deepcopy(decision)
    unsigned.pop("release_certificate", None)
    if certificate.get("decision_sha256") != canonical_sha256(unsigned):
        return False
    fields = dict(certificate)
    certificate_id = fields.pop("certificate_id", None)
    return bool(
        certificate_id == _certificate_id(fields)
        and certificate.get("deterministic") is True
        and certificate.get("real_world_execution_allowed") is False
    )


def verify_release_certificate_with_context(
    decision: dict[str, Any],
    *,
    policy: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    risk_assessment: dict[str, Any],
    evidence_registry: dict[str, Any],
    structured_briefing: dict[str, Any],
    render_plan: dict[str, Any],
    rendered_text: str,
    user_visible_response: dict[str, Any],
) -> bool:
    if not verify_release_certificate(decision):
        return False
    policy_payload = deepcopy(policy)
    claimed_policy_hash = policy_payload.pop("policy_bundle_sha256", None)
    if claimed_policy_hash != canonical_sha256(policy_payload):
        return False
    unsigned = deepcopy(decision)
    unsigned.pop("release_certificate", None)
    expected = build_release_certificate(
        decision_without_certificate=unsigned,
        policy=policy,
        safety_result=safety_result,
        hitl_result=hitl_result,
        risk_assessment=risk_assessment,
        evidence_registry=evidence_registry,
        structured_briefing=structured_briefing,
        render_plan=render_plan,
        rendered_text=rendered_text,
        user_visible_response=user_visible_response,
    )
    return expected == decision["release_certificate"]


__all__ = [
    "build_release_certificate",
    "verify_release_certificate",
    "verify_release_certificate_with_context",
]
