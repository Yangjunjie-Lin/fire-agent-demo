"""Build a proof-carrying briefing from authoritative fields only.

Proof-Carrying Composer is presentation-only: it projects Safety/HITL/risk
authority into ContentUnits and candidate RenderPlans. It does not classify
release status or select the final user-visible subset.
"""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.output.composer.citation_builder import build_citations
from fire_agent_demo.runtime.stages.output.composer.content_units import build_content_units
from fire_agent_demo.runtime.stages.output.composer.identifier_formatter import copy_records
from fire_agent_demo.runtime.stages.output.composer.policy import load_composer_policy
from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    STRUCTURED_BRIEFING_SCHEMA_VERSION,
    VisibilityClass,
)
from fire_agent_demo.runtime.stages.output.composer.render_plan import (
    bind_rendered_text_hash,
    build_render_plan,
    enforce_output_length,
)
from fire_agent_demo.runtime.stages.output.contracts.authority_projection import project_authority


# Candidate presentation classes. Final Gate may only reduce this set.
_CANDIDATE_VISIBILITY = {
    VisibilityClass.PUBLIC_SAFE.value,
    VisibilityClass.PUBLIC_PROHIBITION_NOTICE.value,
    VisibilityClass.PUBLIC_AFTER_HITL.value,
}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _collect_evidence_references(
    actions: list[dict[str, Any]], blocked: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    references: dict[str, dict[str, Any]] = {}
    for action in actions + blocked:
        action_id = str(
            action.get("action_id") or action.get("blocked_action_id") or ""
        )
        for key, kind in (
            ("supporting_rule_ids", "rule"),
            ("supporting_evidence_chunk_ids", "evidence_chunk"),
        ):
            for identifier in _list(action.get(key)):
                source_id = str(identifier or "")
                if not source_id:
                    continue
                record = references.setdefault(
                    source_id,
                    {
                        "source_id": source_id,
                        "reference_type": kind,
                        "supports_action_ids": [],
                    },
                )
                if action_id and action_id not in record["supports_action_ids"]:
                    record["supports_action_ids"].append(action_id)
    return list(references.values())


def _build_release_requirements(
    *,
    projection: dict[str, Any],
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    citation_audit: dict[str, Any],
) -> dict[str, Any]:
    """Neutral requirement facts for Final Gate. Not an authoritative release status."""

    action_ids = {
        str(item.get("action_id"))
        for name in ("safety_approved_actions", "conditionally_approved_actions")
        for item in projection.get(name, [])
        if item.get("action_id")
    }
    supported = set(citation_audit.get("supported_action_ids") or [])
    critical = projection.get("risk_level") in {"high", "critical", "prohibited_auto"}
    soft_release_prohibited = bool(
        _dict(routing_plan.get("degraded_mode")).get("soft_release_prohibited")
        or _dict(canonical_input.get("degradation_requirements")).get(
            "soft_release_prohibited"
        )
    )
    return {
        "authoritative": False,
        "safety_status": projection.get("safety_decision_status"),
        "hitl_required": bool(projection.get("conditionally_approved_actions"))
        or str(projection.get("safety_decision_status") or "")
        == "approved_with_confirmation",
        "hitl_release_eligible": bool(projection.get("hitl_release_eligible")),
        "critical_action_citation_complete": (
            (not critical) or action_ids.issubset(supported)
        ),
        "degraded_soft_release_prohibited": soft_release_prohibited,
        "authority_valid": bool(projection.get("authority_valid")),
        "hitl_receipt_valid": bool(projection.get("hitl_receipt_valid")),
    }


def build_structured_briefing(
    *,
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    agent_output: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    escp_result: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
    risk_assessment: dict[str, Any] | None = None,
    composer_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project Deterministic Safety Assurance authority into language-independent content units.

    Agent Brain prose is retained only in the explicit legacy compatibility
    view. It never creates canonical Proof-Carrying Output Assurance content units.
    Release classification is owned exclusively by the Release Assurance Gate.
    """

    policy = composer_policy or load_composer_policy()
    projection = project_authority(
        safety_result=safety_result,
        hitl_result=hitl_result,
        escp_result=escp_result,
        evidence_registry=evidence_registry,
        risk_assessment=risk_assessment,
    )
    content_units = build_content_units(projection, release_status=None)
    citations, citation_audit = build_citations(
        content_units,
        evidence_registry_ids=projection["evidence_registry_ids"],
    )
    release_requirements = _build_release_requirements(
        projection=projection,
        canonical_input=canonical_input,
        routing_plan=routing_plan,
        citation_audit=citation_audit,
    )
    section_index: dict[str, list[str]] = {}
    for unit in content_units:
        section_index.setdefault(unit["section"], []).append(unit["content_unit_id"])

    canonical_approved = copy_records(projection["safety_approved_actions"])
    canonical_conditional = copy_records(projection["conditionally_approved_actions"])
    canonical_blocked = copy_records(projection["blocked_actions"])
    canonical_revision = copy_records(projection["revision_required_actions"])
    confirmations = copy_records(projection["required_confirmations"])
    # Legacy tests and adapters may still read these compatibility views. They
    # are never used as canonical Proof-Carrying Output Assurance action authority.
    legacy_approved = copy_records(safety_result.get("approved_candidate_actions"))
    approved_compat = (
        canonical_approved + canonical_conditional
        if projection["canonical_available"]
        else legacy_approved
    )
    blocked_compat = copy_records(safety_result.get("blocked_actions_enforced"))
    if not blocked_compat:
        blocked_compat = canonical_blocked
    if not confirmations:
        confirmations = copy_records(hitl_result.get("confirmation_tasks"))
    situation = _dict(agent_output.get("situation_summary"))
    evidence_references = _collect_evidence_references(
        approved_compat, blocked_compat
    )
    source_hashes = projection["hashes"]
    receipt = projection["hitl_release_receipt"]
    result = {
        "schema_version": (
            STRUCTURED_BRIEFING_SCHEMA_VERSION
            if projection["canonical_available"]
            else "structured-briefing-v1"
        ),
        "stage": (
            "deterministic_structured_briefing_m3"
            if projection["canonical_available"]
            else "deterministic_structured_briefing_v1"
        ),
        "stage_display_name": "Proof-Carrying Composer",
        "source_authority": {
            "safety_schema_version": safety_result.get("schema_version"),
            "safety_decision_status": projection["safety_decision_status"],
            "safety_result_sha256": source_hashes["safety_result_sha256"],
            "safety_certificate_id": projection["safety_certificate"].get(
                "certificate_id"
            ),
            "hitl_status": projection["hitl_status"],
            "hitl_result_sha256": source_hashes["hitl_result_sha256"],
            "hitl_receipt_sha256": receipt.get("receipt_sha256"),
            "risk_assessment_sha256": source_hashes["risk_assessment_sha256"],
            "evidence_registry_sha256": source_hashes[
                "evidence_registry_sha256"
            ],
            "composer_policy_sha256": policy["policy_bundle_sha256"],
        },
        "scenario": {
            "incident_type": canonical_input.get("incident_type"),
            "normalized_text": canonical_input.get("normalized_text"),
        },
        "authoritative_risk": projection["risk_assessment"],
        "content_units": content_units,
        "section_index": section_index,
        "action_views": {
            "safety_approved_actions": [
                item["action_id"] for item in canonical_approved
            ],
            "conditionally_approved_actions": [
                item["action_id"] for item in canonical_conditional
            ],
            "revision_required_actions": [
                item["action_id"] for item in canonical_revision
            ],
            "hard_blocked_actions": [
                str(item.get("action_id") or item.get("blocked_action_id"))
                for item in canonical_blocked
            ],
            "hitl_releasable_actions": [
                item["action_id"]
                for item in (
                    canonical_approved + canonical_conditional
                if projection["hitl_release_eligible"]
                else canonical_approved
                if projection["safety_decision_status"] == "approved"
                else []
                )
            ],
            "not_yet_releasable_actions": [
                str(item.get("action_id") or item.get("blocked_action_id"))
                for item in (
                    canonical_conditional + canonical_revision + canonical_blocked
                )
            ],
        },
        "blocked_action_views": {
            "generic_prohibition_notice_ids": [
                item["content_unit_id"]
                for item in content_units
                if item["claim_type"] == "blocked_action_notice"
            ],
            "operational_details_user_visible": False,
        },
        "confirmation_views": {
            "required_confirmation_ids": [
                str(item.get("confirmation_id") or item.get("id"))
                for item in confirmations
            ],
            "hitl_release_receipt": receipt,
        },
        "evidence_basis": {
            "citations": citations,
            "citation_audit": citation_audit,
            "registry_ids": projection["evidence_registry_ids"],
            "references": evidence_references,
            "top_rules": copy_records(
                _dict(agent_output.get("evidence_used")).get("top_rules")
            ),
            "top_evidence": copy_records(
                _dict(agent_output.get("evidence_used")).get("top_evidence")
            ),
        },
        "uncertainty_and_gaps": {
            "evidence_gaps": copy_records(agent_output.get("evidence_gaps")),
            "unresolved_safety_issue_ids": [
                str(item.get("obligation", {}).get("obligation_id") or "")
                for item in copy_records(
                    safety_result.get("unresolved_safety_issues")
                )
            ],
        },
        "routing_context": {
            "stage": routing_plan.get("stage"),
            "selected_tools": copy_records(routing_plan.get("selected_tools")),
            "routing_decisions": copy_records(
                routing_plan.get("routing_decisions")
            ),
            "deferred_tools": copy_records(routing_plan.get("deferred_tools")),
            "blocked_tools": ["field_actuation"],
            "selected_tool_ids": [
                str(item.get("tool_id"))
                for item in copy_records(routing_plan.get("selected_tools"))
                if item.get("tool_id")
            ],
            "degraded_mode": {
                "status": _dict(routing_plan.get("degraded_mode")).get("status"),
                "soft_release_prohibited": bool(
                    _dict(routing_plan.get("degraded_mode")).get(
                        "soft_release_prohibited"
                    )
                ),
            },
        },
        "release_requirements": release_requirements,
        "visibility_summary": {
            "candidate_content_unit_count": len(content_units),
            # Deprecated compatibility string only. Not an authoritative
            # ReleaseStatus. Final Gate ignores this for classification.
            "preliminary_release_status": "unclassified_by_composer",
            "final_gate_can_only_reduce_visibility": True,
        },
        "omission_manifest": {
            "agent_brain_reasoning_omitted": True,
            "operator_free_text_omitted": True,
            "raw_evidence_prose_omitted": True,
            "untrusted_titles_omitted": True,
            "unknown_extensions_omitted": True,
        },
        "composition_audit": {
            "authority_valid": projection["authority_valid"],
            "canonical_m2_fields_available": projection["canonical_available"],
            "compatibility_alias_consistent": projection[
                "compatibility_consistent"
            ],
            "escp_action_set_consistent": projection["escp_consistent"],
            "hitl_receipt_valid": projection["hitl_receipt_valid"],
            "citation_audit": citation_audit,
            "content_units_sha256": canonical_sha256(content_units),
            "presentation_only": True,
            "llm_called": False,
        },
        "real_world_execution_allowed": False,
        # Legacy compatibility fields. They are intentionally excluded from
        # Proof-Carrying Output Assurance authority projection and described as such in the strict schema.
        "situation_assessment": dict(situation),
        "assistive_actions": approved_compat,
        "blocked_actions": blocked_compat,
        "pending_confirmations": confirmations,
        "evidence_gaps": copy_records(agent_output.get("evidence_gaps")),
        "compatibility": {
            "schema": "structured-briefing-v1-compatibility",
            "approved_candidate_actions_authoritative": False,
            "evidence_references": evidence_references,
        },
        "safety_boundary": {
            "safety_status": safety_result.get("status"),
            "hitl_status": hitl_result.get("status"),
            "real_world_execution_allowed": False,
            "composer_can_change_actions": False,
            "composer_can_change_gate": False,
        },
    }
    return result


def build_composition_result(
    *,
    canonical_input: dict[str, Any],
    routing_plan: dict[str, Any],
    agent_output: dict[str, Any],
    safety_result: dict[str, Any],
    hitl_result: dict[str, Any],
    escp_result: dict[str, Any] | None = None,
    evidence_registry: dict[str, Any] | None = None,
    risk_assessment: dict[str, Any] | None = None,
    output_language: str = "zh-CN",
    composer_policy: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the canonical composition artifact before Final Gate.

    The candidate RenderPlan may include a presentation supersets of units.
    The Release Assurance Gate exclusively selects the final visible subset.
    """

    policy = composer_policy or load_composer_policy()
    language_supported = output_language in policy["supported_languages"]
    briefing = build_structured_briefing(
        canonical_input=canonical_input,
        routing_plan=routing_plan,
        agent_output=agent_output,
        safety_result=safety_result,
        hitl_result=hitl_result,
        escp_result=escp_result,
        evidence_registry=evidence_registry,
        risk_assessment=risk_assessment,
        composer_policy=policy,
    )
    if not language_supported:
        plan = build_render_plan(
            visible_units=[],
            citations=[],
            language="und",
            policy=policy,
        )
        plan = bind_rendered_text_hash(plan, "")
        return {
            "schema_version": "composer-result-v2",
            "stage": "deterministic_natural_language_composition_v2",
            "language": "und",
            "structured_briefing": briefing,
            "render_plan": plan,
            "rendered_views": {},
            "composition_audit": {
                **briefing["composition_audit"],
                "pre_final_gate_visible_content_unit_ids": [],
                "pre_final_gate_omitted_content_unit_ids": [
                    item["content_unit_id"]
                    for item in briefing["content_units"]
                ],
                "visibility_reason_codes": ["unsupported_language"],
                "render_plan_sha256": canonical_sha256(plan),
            },
            "display_text": "",
            "real_world_execution_allowed": False,
        }
    citations = briefing["evidence_basis"]["citations"]
    candidate_units = [
        item
        for item in briefing["content_units"]
        if item.get("visibility_class") in _CANDIDATE_VISIBILITY
    ]
    omitted = [
        item
        for item in briefing["content_units"]
        if item.get("visibility_class") not in _CANDIDATE_VISIBILITY
    ]
    plan = build_render_plan(
        visible_units=candidate_units,
        citations=citations,
        language=output_language,
        policy=policy,
    )
    plan, text = enforce_output_length(
        plan, max_output_length=int(policy["max_output_length"])
    )
    plan = bind_rendered_text_hash(plan, text)
    return {
        "schema_version": "composer-result-v2",
        "stage": "deterministic_natural_language_composition_v2",
        "language": output_language,
        "structured_briefing": briefing,
        "render_plan": plan,
        "rendered_views": {output_language: text},
        "composition_audit": {
            **briefing["composition_audit"],
            "pre_final_gate_visible_content_unit_ids": [
                item["content_unit_id"] for item in candidate_units
            ],
            "pre_final_gate_omitted_content_unit_ids": [
                item["content_unit_id"] for item in omitted
            ],
            "visibility_reason_codes": ["candidate_presentation_only"],
            "render_plan_sha256": canonical_sha256(plan),
        },
        "display_text": text,
        "real_world_execution_allowed": False,
    }
