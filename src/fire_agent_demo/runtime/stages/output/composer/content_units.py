"""Build language-independent proof-carrying content units."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    ClaimType,
    ReleaseRequirement,
    VisibilityClass,
)
from fire_agent_demo.runtime.stages.output.contracts.content_unit_factory import (
    build_content_unit,
)
from fire_agent_demo.runtime.stages.output.contracts.identifiers import validate_canonical_id


def _strings(value: Any) -> list[str]:
    return sorted({str(item) for item in value}) if isinstance(value, list) else []


def build_content_units(
    projection: dict[str, Any],
    *,
    scenario_present: bool = False,
    evidence_gap_present: bool = False,
    uncertainty_present: bool = False,
    degraded_mode: bool = False,
) -> list[dict[str, Any]]:
    units: list[dict[str, Any]] = []
    if scenario_present:
        units.append(
            build_content_unit(
                claim_type=ClaimType.SCENARIO_FACT,
                section="scenario",
                authority_stage="canonical_input",
                source_path="canonical_input",
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="scenario_summary",
                ordering_key="0050:scenario",
            )
        )
    risk_level = str(projection.get("risk_level") or "unknown")
    units.append(
        build_content_unit(
            claim_type=ClaimType.RISK_STATEMENT,
            section="risk",
            authority_stage="risk_assessment",
            source_path="risk_assessment.risk_level",
            visibility=VisibilityClass.PUBLIC_SAFE,
            requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
            template_key="risk_statement",
            template_arguments={"risk_level": risk_level},
            ordering_key="0100:risk",
        )
    )
    decision_map = projection.get("action_decision_by_id")
    decision_map = decision_map if isinstance(decision_map, dict) else {}

    def action_unit(
        action: dict[str, Any],
        *,
        claim_type: ClaimType,
        visibility: VisibilityClass,
        requirement: ReleaseRequirement,
        source_name: str,
        index: int,
    ) -> dict[str, Any]:
        action_id = validate_canonical_id(action.get("action_id"), field="action_id")
        decision = decision_map.get(action_id)
        decision = decision if isinstance(decision, dict) else {}
        evidence = _strings(decision.get("supporting_evidence_ids"))
        rules = _strings(decision.get("supporting_rule_ids"))
        states = _strings(decision.get("supporting_state_ids"))
        return build_content_unit(
            claim_type=claim_type,
            section="actions",
            authority_stage="safety_checker",
            source_path=f"safety_result.{source_name}[action_id={action_id}]",
            visibility=visibility,
            requirement=requirement,
            template_key=claim_type.value,
            template_arguments={"action_id": action_id},
            action_id=action_id,
            policy_ids=_strings(decision.get("policy_ids")),
            obligation_ids=_strings(decision.get("obligation_ids")),
            rule_ids=rules,
            evidence_ids=evidence,
            state_ids=states,
            support_status=str(decision.get("support_status") or "missing"),
            sensitivity="operational_assistive",
            ordering_key=f"0200:{index:04d}:{action_id}",
        )

    for index, action in enumerate(projection.get("safety_approved_actions", [])):
        units.append(
            action_unit(
                action,
                claim_type=ClaimType.APPROVED_ACTION,
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.SAFETY_APPROVED,
                source_name="safety_approved_actions",
                index=index,
            )
        )
    for index, action in enumerate(
        projection.get("conditionally_approved_actions", [])
    ):
        units.append(
            action_unit(
                action,
                claim_type=ClaimType.CONDITIONAL_ACTION,
                visibility=VisibilityClass.PUBLIC_AFTER_HITL,
                requirement=ReleaseRequirement.HITL_CONFIRMED,
                source_name="conditionally_approved_actions",
                index=index,
            )
        )
    for index, action in enumerate(projection.get("revision_required_actions", [])):
        units.append(
            action_unit(
                action,
                claim_type=ClaimType.REVISION_NOTICE,
                visibility=VisibilityClass.WITHHELD_REVISION,
                requirement=ReleaseRequirement.NEVER_USER_VISIBLE,
                source_name="revision_required_actions",
                index=index,
            )
        )
    for index, action in enumerate(projection.get("blocked_actions", [])):
        raw_id = action.get("action_id") or action.get("blocked_action_id")
        blocked_id = validate_canonical_id(raw_id, field="blocked_action_id")
        units.append(
            build_content_unit(
                claim_type=ClaimType.BLOCKED_ACTION_NOTICE,
                section="prohibitions",
                authority_stage="safety_checker",
                source_path=f"safety_result.blocked_actions[id={blocked_id}]",
                visibility=VisibilityClass.PUBLIC_PROHIBITION_NOTICE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="blocked_action_notice",
                template_arguments={"blocked_action_id": blocked_id},
                blocked_action_id=blocked_id,
                sensitivity="generic_prohibition_only",
                ordering_key=f"0300:{index:04d}:{blocked_id}",
            )
        )
    for index, item in enumerate(projection.get("required_confirmations", [])):
        confirmation_id = validate_canonical_id(
            item.get("confirmation_id") or item.get("id"),
            field="confirmation_id",
        )
        units.append(
            build_content_unit(
                claim_type=ClaimType.CONFIRMATION_REQUEST,
                section="confirmations",
                authority_stage="safety_checker",
                source_path=(
                    "safety_result.required_confirmations"
                    f"[confirmation_id={confirmation_id}]"
                ),
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="confirmation_request",
                template_arguments={"confirmation_id": confirmation_id},
                confirmation_id=confirmation_id,
                ordering_key=f"0400:{index:04d}:{confirmation_id}",
            )
        )
    if projection.get("evidence_registry_ids"):
        units.append(
            build_content_unit(
                claim_type=ClaimType.EVIDENCE_REFERENCE,
                section="evidence",
                authority_stage="safety_checker",
                source_path="safety_result.action_decisions",
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="evidence_basis_notice",
                support_status="action_bound",
                ordering_key="0500:evidence-basis",
            )
        )
    if evidence_gap_present:
        units.append(
            build_content_unit(
                claim_type=ClaimType.EVIDENCE_GAP,
                section="uncertainty",
                authority_stage="safety_checker",
                source_path="safety_result.unresolved_safety_issues",
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="evidence_gap_notice",
                ordering_key="0600:evidence-gap",
            )
        )
    elif uncertainty_present:
        units.append(
            build_content_unit(
                claim_type=ClaimType.UNCERTAINTY_NOTICE,
                section="uncertainty",
                authority_stage="safety_checker",
                source_path="safety_result.required_confirmations",
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="uncertainty_notice",
                ordering_key="0600:uncertainty",
            )
        )
    if degraded_mode:
        units.append(
            build_content_unit(
                claim_type=ClaimType.DEGRADED_MODE_NOTICE,
                section="routing",
                authority_stage="composer_policy",
                source_path="composer_policy.visibility_policy.unknown_visibility_effect",
                visibility=VisibilityClass.PUBLIC_SAFE,
                requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
                template_key="degraded_mode_notice",
                ordering_key="0700:degraded-mode",
            )
        )
    units.append(
        build_content_unit(
            claim_type=ClaimType.SAFETY_BOUNDARY_NOTICE,
            section="safety_boundary",
            authority_stage="composer_policy",
            source_path="composer_policy.required_safety_notices",
            visibility=VisibilityClass.PUBLIC_SAFE,
            requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
            template_key="real_world_execution_prohibited",
            ordering_key="9000:safety-boundary",
        )
    )
    return sorted(units, key=lambda item: item["ordering_key"])


__all__ = ["build_content_units"]
