"""Decision-neutral ContentUnit construction shared by output stages."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    CONTENT_UNIT_SCHEMA_VERSION,
    ClaimType,
    ReleaseRequirement,
    VisibilityClass,
)
from fire_agent_demo.runtime.stages.output.contracts.identifiers import (
    validate_canonical_id,
)


def build_content_unit(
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


__all__ = ["build_content_unit"]
