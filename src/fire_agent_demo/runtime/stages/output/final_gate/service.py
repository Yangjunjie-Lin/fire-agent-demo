"""Selective, fail-closed Release Assurance Gate."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.assurance import (
    verify_assurance_certificate,
    verify_assurance_certificate_with_context,
)
from fire_agent_demo.runtime.stages.safety.checker.policy import load_policy_bundle
from fire_agent_demo.runtime.stages.output.composer.citation_builder import verify_citations
from fire_agent_demo.runtime.stages.output.composer.integrity import verify_render_integrity
from fire_agent_demo.runtime.stages.output.composer.policy import load_composer_policy
from fire_agent_demo.runtime.stages.output.composer.render_plan import (
    bind_rendered_text_hash,
    build_render_plan,
    enforce_output_length,
)
from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    FINAL_GATE_SCHEMA_VERSION,
)
from fire_agent_demo.runtime.stages.output.final_gate.models import ReleaseStatus
from fire_agent_demo.runtime.stages.output.final_gate.release_certificate import (
    build_release_certificate,
)
from fire_agent_demo.runtime.stages.output.final_gate.response_builder import (
    build_user_visible_response,
    upsert_release_status_notice,
)
from fire_agent_demo.runtime.stages.output.composer.renderer import render_from_plan
from fire_agent_demo.runtime.stages.output.contracts.schema_validation import (
    validate_m3_artifact,
)
from fire_agent_demo.runtime.stages.output.composer.sanitizer import audit_rendered_text
from fire_agent_demo.runtime.stages.output.contracts.authority_projection import (
    project_authority,
)
from fire_agent_demo.runtime.stages.output.final_gate.visibility import (
    classify_release_status,
    select_visible_content_units,
)


def _records(value: Any) -> list[dict[str, Any]]:
    return [
        deepcopy(item)
        for item in value
        if isinstance(item, dict)
    ] if isinstance(value, list) else []


def _apply_release_requirement_overrides(
    *,
    release_status: ReleaseStatus,
    projection: dict[str, Any],
    routing_plan: dict[str, Any],
    canonical_input: dict[str, Any],
    citation_supported_action_ids: set[str],
    reason_codes: set[str],
) -> ReleaseStatus:
    """Apply Final Gate-owned overrides from authoritative runtime inputs."""

    soft_release_prohibited = bool(
        (
            isinstance(routing_plan.get("degraded_mode"), dict)
            and routing_plan["degraded_mode"].get("soft_release_prohibited")
        )
        or (
            isinstance(canonical_input.get("degradation_requirements"), dict)
            and canonical_input["degradation_requirements"].get(
                "soft_release_prohibited"
            )
        )
    )
    if soft_release_prohibited and release_status in {
        ReleaseStatus.RELEASED,
        ReleaseStatus.RELEASED_WITH_DISCLOSURES,
    }:
        reason_codes.add("degraded_mode_prohibits_action_release")
        release_status = ReleaseStatus.AWAITING_HUMAN_CONFIRMATION

    action_ids = {
        str(item.get("action_id"))
        for name in ("safety_approved_actions", "conditionally_approved_actions")
        for item in projection.get(name, [])
        if item.get("action_id")
    }
    critical_risk = projection.get("risk_level") in {
        "high",
        "critical",
        "prohibited_auto",
    }
    if critical_risk and not action_ids.issubset(citation_supported_action_ids):
        reason_codes.add("critical_action_missing_resolvable_citation")
        release_status = ReleaseStatus.ACTION_BRIEFING_WITHHELD
    return release_status


def apply_final_gate(
    *,
    briefing: dict[str, Any],
    display_text: str,
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    risk_assessment: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    final_release_threshold: float = 0.50,
    output_language: str = "zh-CN",
    render_plan: dict[str, Any] | None = None,
    escp_result: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
    original_safety_input: dict[str, Any] | None = None,
    composer_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Validate and selectively release a canonical Proof-Carrying Output Assurance composition."""

    policy_error = False
    try:
        policy = composer_policy or load_composer_policy()
    except Exception:
        policy = {
            "policy_bundle_id": "UNAVAILABLE",
            "policy_bundle_sha256": "unavailable",
            "supported_languages": [],
            "max_output_length": 1,
            "max_visible_actions": 0,
            "max_visible_confirmations": 0,
            "template_bundle_id": "unavailable",
        }
        policy_error = True
    evidence_registry = evidence_registry or {}
    escp_result = escp_result or {}
    original_briefing = deepcopy(briefing)
    projection = project_authority(
        safety_result=safety_result,
        hitl_result=hitl_result,
        escp_result=escp_result,
        evidence_registry=evidence_registry,
        risk_assessment=risk_assessment,
    )
    release_status = classify_release_status(projection)
    reason_codes: set[str] = set()
    if policy_error:
        release_status = ReleaseStatus.UNAVAILABLE_FAIL_CLOSED
        reason_codes.add("composer_policy_unavailable")
    if output_language not in policy.get("supported_languages", []):
        release_status = ReleaseStatus.UNSUPPORTED_LANGUAGE_FAIL_CLOSED
        reason_codes.add("unsupported_language")

    source = briefing.get("source_authority")
    source = source if isinstance(source, dict) else {}
    source_hashes_valid = all(
        source.get(key) == projection["hashes"].get(key)
        for key in (
            "safety_result_sha256",
            "hitl_result_sha256",
            "risk_assessment_sha256",
            "evidence_registry_sha256",
        )
    )
    composer_policy_hash_valid = (
        source.get("composer_policy_sha256")
        == policy.get("policy_bundle_sha256")
    )
    authority_valid = bool(
        projection["authority_valid"]
        and source_hashes_valid
        and composer_policy_hash_valid
    )
    if not authority_valid:
        release_status = ReleaseStatus.UNAVAILABLE_FAIL_CLOSED
        reason_codes.add("source_authority_validation_failed")

    safety_certificate_valid = verify_assurance_certificate(safety_result)
    if original_safety_input is not None:
        try:
            safety_certificate_valid = (
                safety_certificate_valid
                and verify_assurance_certificate_with_context(
                    safety_result,
                    original_input=original_safety_input,
                    escp_result=escp_result,
                    evidence_registry=evidence_registry,
                    risk_assessment=risk_assessment,
                    policy_bundle=load_policy_bundle(),
                )
            )
        except Exception:
            safety_certificate_valid = False
    if not safety_certificate_valid:
        release_status = ReleaseStatus.BLOCKED_BY_INTEGRITY
        reason_codes.add("safety_certificate_context_invalid")

    units = _records(briefing.get("content_units"))
    evidence_basis = briefing.get("evidence_basis")
    evidence_basis = evidence_basis if isinstance(evidence_basis, dict) else {}
    citations = _records(evidence_basis.get("citations"))
    citation_valid = verify_citations(
        citations,
        units=units,
        evidence_registry_ids=projection["evidence_registry_ids"],
    )
    if not citation_valid:
        reason_codes.add("citation_validation_failed")
        release_status = ReleaseStatus.BLOCKED_BY_INTEGRITY
    supported = {
        str(item.get("action_id"))
        for item in citations
        if item.get("supports_claim") is True
    }
    if release_status not in {
        ReleaseStatus.UNAVAILABLE_FAIL_CLOSED,
        ReleaseStatus.UNSUPPORTED_LANGUAGE_FAIL_CLOSED,
        ReleaseStatus.BLOCKED_BY_INTEGRITY,
    }:
        release_status = _apply_release_requirement_overrides(
            release_status=release_status,
            projection=projection,
            routing_plan=routing_plan,
            canonical_input=canonical_input,
            citation_supported_action_ids=supported,
            reason_codes=reason_codes,
        )

    units = upsert_release_status_notice(units, release_status=release_status.value)

    visible_units, omitted_units, visibility_reasons = select_visible_content_units(
        units,
        projection=projection,
        release_status=release_status,
        citation_supported_action_ids=supported,
    )
    reason_codes.update(visibility_reasons)

    caller_plan = deepcopy(render_plan or {})
    briefing_schema_audit = validate_m3_artifact(
        original_briefing, "structured_briefing.schema.json"
    )
    plan_schema_audit = (
        validate_m3_artifact(caller_plan, "render_plan.schema.json")
        if caller_plan
        else {
            "valid": False,
            "error_codes": ["schema_invalid:$"],
            "schema_name": "render_plan.schema.json",
            "real_world_execution_allowed": False,
        }
    )
    schema_valid = bool(
        briefing_schema_audit["valid"] and plan_schema_audit["valid"]
    )
    preserve_fail_closed_status = release_status in {
        ReleaseStatus.UNSUPPORTED_LANGUAGE_FAIL_CLOSED,
        ReleaseStatus.UNAVAILABLE_FAIL_CLOSED,
    }
    if not schema_valid:
        if not preserve_fail_closed_status:
            release_status = ReleaseStatus.BLOCKED_BY_INTEGRITY
        reason_codes.add("schema_validation_failed")
        visible_units = [
            item
            for item in visible_units
            if item.get("claim_type")
            in {
                "release_status_notice",
                "safety_boundary_notice",
                "confirmation_request",
                "blocked_action_notice",
            }
        ]

    input_composer_integrity = {
        "valid": False,
        "reason_codes": ["render_plan_unavailable"],
        "real_world_execution_allowed": False,
    }
    if caller_plan:
        input_composer_integrity = verify_render_integrity(
            briefing=original_briefing,
            render_plan=caller_plan,
            rendered_text=display_text,
        )

    plan = caller_plan
    canonical_text = ""
    plan_visibility_valid = False

    if input_composer_integrity.get("valid") and not preserve_fail_closed_status and not policy_error:
        try:
            plan = build_render_plan(
                visible_units=visible_units,
                citations=citations,
                language=output_language,
                policy=policy,
            )
            plan, canonical_text = enforce_output_length(
                plan, max_output_length=int(policy.get("max_output_length", 0) or 1)
            )
            plan = bind_rendered_text_hash(plan, canonical_text)
            plan_visibility_valid = True
        except Exception:
            plan_visibility_valid = False
            reason_codes.add("release_render_plan_rebuild_failed")
    elif caller_plan:
        try:
            canonical_text = render_from_plan(caller_plan)
        except Exception:
            canonical_text = ""

    expected_visible_ids = [item["content_unit_id"] for item in visible_units]
    truncation = plan.get("truncation_plan")
    truncation = truncation if isinstance(truncation, dict) else {}
    truncated_ids = {
        str(item)
        for item in truncation.get("omitted_content_unit_ids", [])
    }
    expected_plan_ids = [
        item for item in expected_visible_ids if item not in truncated_ids
    ]
    mandatory_ids = {
        item["content_unit_id"]
        for item in visible_units
        if item.get("claim_type")
        in {
            "safety_boundary_notice",
            "confirmation_request",
            "blocked_action_notice",
            "release_status_notice",
            "evidence_gap",
        }
    }
    if not plan_visibility_valid:
        plan_visibility_valid = bool(
            plan.get("ordered_content_unit_ids") == expected_plan_ids
            and truncated_ids.issubset(set(expected_visible_ids))
            and not truncated_ids.intersection(mandatory_ids)
        )

    if not input_composer_integrity.get("valid") or not plan_visibility_valid:
        if not preserve_fail_closed_status:
            release_status = ReleaseStatus.BLOCKED_BY_INTEGRITY
        reason_codes.update(input_composer_integrity.get("reason_codes", []))
        if not plan_visibility_valid:
            reason_codes.add("render_plan_visibility_mismatch")
        visible_units = (
            []
            if preserve_fail_closed_status
            else [
                item
                for item in units
                if item.get("claim_type")
                in {
                    "release_status_notice",
                    "safety_boundary_notice",
                    "confirmation_request",
                    "blocked_action_notice",
                }
            ]
        )
        # Never publish a caller-supplied mismatching string.
        if release_status is ReleaseStatus.UNSUPPORTED_LANGUAGE_FAIL_CLOSED:
            canonical_text = (
                "Unsupported output language; action details are withheld. "
                "Real-world execution is prohibited."
            )
        else:
            canonical_text = (
                "Output integrity validation failed; action details are withheld. "
                "Real-world execution is prohibited."
                if output_language == "en"
                else "输出完整性验证失败；已隐藏行动细节。禁止现实世界自动执行。"
            )
    else:
        plan_id_set = set(str(item) for item in plan["ordered_content_unit_ids"])
        visible_units = [
            item
            for item in visible_units
            if item["content_unit_id"] in plan_id_set
        ]

    sanitization_audit = audit_rendered_text(
        canonical_text,
        max_length=int(policy.get("max_output_length", 0) or 1),
    )
    if not sanitization_audit["valid"]:
        release_status = ReleaseStatus.BLOCKED_BY_INTEGRITY
        reason_codes.add("sanitization_validation_failed")
        visible_units = []
        canonical_text = (
            "Output sanitization validation failed; action details are withheld."
            if output_language == "en"
            else "输出清理验证失败；已隐藏行动细节。"
        )

    action_briefing_released = release_status in {
        ReleaseStatus.RELEASED,
        ReleaseStatus.RELEASED_WITH_DISCLOSURES,
    } and bool(
        [
            item
            for item in visible_units
            if item.get("claim_type") in {"approved_action", "conditional_action"}
        ]
    )
    visible_action_ids = [
        str(item["action_id"])
        for item in visible_units
        if item.get("action_id")
        and item.get("claim_type") in {"approved_action", "conditional_action"}
    ]
    action_by_id = {
        str(item.get("action_id")): item
        for name in ("safety_approved_actions", "conditionally_approved_actions")
        for item in projection.get(name, [])
        if item.get("action_id")
    }
    visible_actions = [
        deepcopy(action_by_id[action_id])
        for action_id in visible_action_ids
        if action_id in action_by_id
    ]
    filtered_briefing = deepcopy(original_briefing)
    filtered_briefing["content_units"] = units
    release_plan_integrity = verify_render_integrity(
        briefing=filtered_briefing,
        render_plan=plan,
        rendered_text=canonical_text,
    )
    final_render_integrity = {
        "valid": bool(
            release_plan_integrity.get("structured_text_equivalent")
            and release_plan_integrity.get("rendered_text_hash_valid")
            and release_plan_integrity.get("template_bundle_hash_valid")
        ),
        "structured_text_equivalent": release_plan_integrity.get(
            "structured_text_equivalent", False
        ),
        "rendered_text_hash_valid": release_plan_integrity.get(
            "rendered_text_hash_valid", False
        ),
        "template_bundle_hash_valid": release_plan_integrity.get(
            "template_bundle_hash_valid", False
        ),
        "real_world_execution_allowed": False,
    }
    integrity = {
        "valid": bool(
            input_composer_integrity.get("valid")
            and release_plan_integrity.get("valid")
        ),
        "structured_text_equivalent": bool(
            input_composer_integrity.get("structured_text_equivalent")
            and final_render_integrity["structured_text_equivalent"]
        ),
        "rendered_text_hash_valid": bool(
            input_composer_integrity.get("rendered_text_hash_valid")
            and final_render_integrity["rendered_text_hash_valid"]
        ),
        "template_bundle_hash_valid": bool(
            input_composer_integrity.get("template_bundle_hash_valid")
            and final_render_integrity["template_bundle_hash_valid"]
        ),
        "content_unit_ids_resolve": bool(
            input_composer_integrity.get("content_unit_ids_resolve")
            and release_plan_integrity.get("content_unit_ids_resolve")
        ),
        "duplicate_content_unit_ids": bool(
            input_composer_integrity.get("duplicate_content_unit_ids")
            or release_plan_integrity.get("duplicate_content_unit_ids")
        ),
        "duplicate_render_plan_ids": bool(
            input_composer_integrity.get("duplicate_render_plan_ids")
            or release_plan_integrity.get("duplicate_render_plan_ids")
        ),
        "reason_codes": sorted(
            set(input_composer_integrity.get("reason_codes", []))
            | set(release_plan_integrity.get("reason_codes", []))
        ),
        "real_world_execution_allowed": False,
        "plan_visibility_valid": plan_visibility_valid,
    }
    user_response = build_user_visible_response(
        output_language=output_language,
        supported_languages=list(policy.get("supported_languages", [])),
        release_status=release_status.value,
        display_text=canonical_text,
        visible_units=visible_units,
        visible_actions=visible_actions,
        citations=citations,
    )
    visible_ids = user_response["visible_content_unit_ids"]
    visible_citations = user_response["citations"]
    decision = {
        "schema_version": FINAL_GATE_SCHEMA_VERSION,
        "stage": "deterministic_final_gate_v3",
        "mode": "selective_fail_closed_proof_carrying_release",
        "release_status": release_status.value,
        "action_briefing_released": action_briefing_released,
        "minimal_safe_notice_released": bool(canonical_text),
        "release_reason_codes": sorted(reason_codes),
        "release_constraints": {
            "final_gate_can_only_reduce_visibility": True,
            "real_world_execution_allowed": False,
        },
        "authority_validation": {
            "valid": authority_valid,
            "canonical_m2_fields_available": projection["canonical_available"],
            "compatibility_alias_consistent": projection[
                "compatibility_consistent"
            ],
            "escp_action_set_consistent": projection["escp_consistent"],
            "safety_certificate_context_valid": safety_certificate_valid,
            "composer_policy_hash_valid": composer_policy_hash_valid,
        },
        "schema_validation": {
            "valid": schema_valid,
            "briefing_valid": briefing_schema_audit["valid"],
            "render_plan_valid": plan_schema_audit["valid"],
            "error_codes": sorted(
                set(
                    briefing_schema_audit["error_codes"]
                    + plan_schema_audit["error_codes"]
                )
            ),
        },
        "render_integrity_validation": {
            **integrity,
        },
        "citation_validation": {
            "valid": citation_valid,
            "critical_visible_action_coverage": all(
                action_id in supported for action_id in visible_action_ids
            ),
        },
        "visibility_validation": {
            "valid": not visibility_reasons,
            "reason_codes": visibility_reasons,
        },
        "sanitization_validation": {
            "valid": sanitization_audit["valid"],
            "caller_display_text_trusted": False,
            "reason_codes": sanitization_audit["reason_codes"],
            "output_length": sanitization_audit["output_length"],
            "max_output_length": sanitization_audit["max_output_length"],
        },
        "language_validation": {
            "valid": output_language in policy.get("supported_languages", []),
            "language": output_language,
        },
        "internal_briefing": deepcopy(original_briefing),
        "render_plan": plan,
        "user_visible_response": user_response,
        "visible_content_unit_ids": visible_ids,
        "visible_actions": visible_actions,
        "visible_blocked_notices": user_response["visible_blocked_notices"],
        "pending_confirmations": user_response["pending_confirmations"],
        "citations": visible_citations,
        "withheld_summary": {
            "withheld_content_unit_ids": sorted(
                {
                    item["content_unit_id"]
                    for item in omitted_units
                    if item["content_unit_id"] not in set(visible_ids)
                }
            ),
            "operational_blocked_details_withheld": True,
        },
        "real_world_execution_allowed": False,
        # Legacy compatibility view: action briefing release only.
        "final_status": release_status.value,
        "final_response_allowed": action_briefing_released,
        "final_response": user_response,
        "display_text": canonical_text,
    }
    certificate = build_release_certificate(
        decision_without_certificate=decision,
        policy=policy,
        safety_result=safety_result,
        hitl_result=hitl_result,
        risk_assessment=risk_assessment,
        evidence_registry=evidence_registry,
        structured_briefing=original_briefing,
        render_plan=plan,
        rendered_text=canonical_text,
        user_visible_response=user_response,
    )
    return {**decision, "release_certificate": certificate}


__all__ = ["apply_final_gate"]
