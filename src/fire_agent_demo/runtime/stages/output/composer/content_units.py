"""Build language-independent proof-carrying content units."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    CONTENT_UNIT_SCHEMA_VERSION,
    ClaimType,
    ReleaseRequirement,
    VisibilityClass,
)
from fire_agent_demo.runtime.stages.output.contracts.identifiers import validate_canonical_id


def _strings(value: Any) -> list[str]:
    return sorted({str(item) for item in value}) if isinstance(value, list) else []


def _unit(
    *,
    claim_type: ClaimType,
    section: str,
    authority_stage: str,
    source_path: str,
    visibility: VisibilityClass,
    requirement: ReleaseRequirement,
    template_key: str,
    template_arguments: dict[str, Any] | None = None,
    action_id: str | None = None,
    blocked_action_id: str | None = None,
    confirmation_id: str | None = None,
    policy_ids: list[str] | None = None,
    obligation_ids: list[str] | None = None,
    rule_ids: list[str] | None = None,
    evidence_ids: list[str] | None = None,
    state_ids: list[str] | None = None,
    support_status: str = "not_applicable",
    sensitivity: str = "public",
    ordering_key: str,
) -> dict[str, Any]:
    for field, value in (
        ("action_id", action_id),
        ("blocked_action_id", blocked_action_id),
        ("confirmation_id", confirmation_id),
    ):
        if value is not None:
            validate_canonical_id(value, field=field)
    seed = {
        "claim_type": claim_type.value,
        "source": source_path,
        "action_id": action_id,
        "blocked_action_id": blocked_action_id,
        "confirmation_id": confirmation_id,
        "template_key": template_key,
        "ordering_key": ordering_key,
    }
    return {
        "schema_version": CONTENT_UNIT_SCHEMA_VERSION,
        "content_unit_id": "CU_" + canonical_sha256(seed)[:24].upper(),
        "claim_type": claim_type.value,
        "section": section,
        "authority_stage": authority_stage,
        "authoritative_source_path": source_path,
        "visibility_class": visibility.value,
        "release_requirement": requirement.value,
        "template_key": template_key,
        "template_arguments": template_arguments or {},
        "action_id": action_id,
        "blocked_action_id": blocked_action_id,
        "confirmation_id": confirmation_id,
        "policy_ids": sorted(set(policy_ids or [])),
        "obligation_ids": sorted(set(obligation_ids or [])),
        "rule_ids": sorted(set(rule_ids or [])),
        "evidence_ids": sorted(set(evidence_ids or [])),
        "state_ids": sorted(set(state_ids or [])),
        "support_status": support_status,
        "sensitivity": sensitivity,
        "ordering_key": ordering_key,
        "language_independent": True,
        "real_world_execution_allowed": False,
    }


def build_content_units(
    projection: dict[str, Any],
    *,
    release_status: str | None = None,
) -> list[dict[str, Any]]:
    units: list[dict[str, Any]] = []
    risk_level = str(projection.get("risk_level") or "unknown")
    units.append(
        _unit(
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
        return _unit(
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
            _unit(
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
            _unit(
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
    units.append(
        _unit(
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
    if release_status:
        units.append(build_release_status_notice(release_status))
    return sorted(units, key=lambda item: item["ordering_key"])


def build_release_status_notice(release_status: str) -> dict[str, Any]:
    """Build the release-status notice unit. Status string is Final Gate authority."""

    return _unit(
        claim_type=ClaimType.RELEASE_STATUS_NOTICE,
        section="safety_boundary",
        authority_stage="final_gate",
        source_path="final_gate.release_status",
        visibility=VisibilityClass.PUBLIC_SAFE,
        requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
        template_key="release_status_notice",
        template_arguments={"release_status": release_status},
        ordering_key="8900:release-status",
    )


def upsert_release_status_notice(
    units: list[dict[str, Any]], *, release_status: str
) -> list[dict[str, Any]]:
    """Replace or insert the authoritative release-status notice."""

    retained = [
        item
        for item in units
        if item.get("claim_type") != ClaimType.RELEASE_STATUS_NOTICE.value
    ]
    retained.append(build_release_status_notice(release_status))
    return sorted(retained, key=lambda item: item["ordering_key"])


__all__ = [
    "build_content_units",
    "build_release_status_notice",
    "upsert_release_status_notice",
]
