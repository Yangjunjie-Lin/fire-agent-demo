"""Compile validated candidates into the single canonical PlanDependency Contract."""

from __future__ import annotations

from typing import Mapping

from ..adapters.dependency_adapter import PLAN_SCOPE_ID
from ..contracts import DEPENDENCY_SCHEMA_VERSION, PlanDependency, PlanVersion
from ..contracts.common import stable_hash
from .contracts import DependencyCandidate, LogicalGroupRecord
from .enums import CandidateStatus, SourceClassification


def _dependency_id(candidate: DependencyCandidate) -> str:
    identity = {
        "plan_version_id": candidate.plan_version_id,
        "plan_step_id": candidate.plan_step_id,
        "action_id": candidate.action_id,
        "dependency_type": candidate.dependency_type,
        "dependency_source_id": candidate.dependency_source_id,
        "relation_type": candidate.relation_type,
        "logical_group_key": candidate.proposed_logical_group_key,
        "logical_operator": candidate.proposed_logical_operator,
        "source_version": candidate.source_version,
        "snapshot_id": candidate.snapshot_id,
        "valid_from": candidate.valid_from,
        "valid_until": candidate.valid_until,
    }
    return f"DEP_{stable_hash(identity)[:24].upper()}"


def _propagation_policy(candidate: DependencyCandidate) -> str:
    if candidate.relation_type == "BLOCKS" and candidate.is_hard:
        return "IMMEDIATE_BLOCK"
    if candidate.dependency_type == "CONFIRMATION":
        return "REQUIRE_HITL"
    if candidate.relation_type == "DEPENDS_ON":
        return "INVALIDATE_PLAN_SUFFIX"
    return "RECHECK_DEPENDENCY"


def compile_plan_dependencies(
    *,
    plan: PlanVersion,
    candidates: tuple[DependencyCandidate, ...],
    logical_groups: tuple[LogicalGroupRecord, ...],
) -> tuple[PlanDependency, ...]:
    group_ids: Mapping[str, str] = {
        item.logical_group_key: item.logical_group_id
        for item in logical_groups
        if item.valid
    }
    result: list[PlanDependency] = []
    for candidate in candidates:
        if candidate.candidate_status == CandidateStatus.REJECTED.value:
            continue
        current = candidate.proposed_status
        validation_status = (
            "VALIDATED"
            if current == "VALID"
            and candidate.candidate_status == CandidateStatus.VALIDATED.value
            else "INVALID"
            if current in {"INVALID", "CONFLICTED"}
            else "INCOMPLETE"
        )
        review_status = (
            "REVIEWED"
            if candidate.source_classification
            in {
                SourceClassification.AUTHORITATIVE.value,
                SourceClassification.DERIVED_DETERMINISTIC.value,
            }
            and candidate.candidate_status != CandidateStatus.REQUIRES_REVIEW.value
            else "UNREVIEWED"
        )
        result.append(
            PlanDependency(
                dependency_id=_dependency_id(candidate),
                plan_id=plan.plan_id,
                plan_version_id=plan.plan_version_id,
                plan_step_id=candidate.plan_step_id or PLAN_SCOPE_ID,
                action_id=candidate.action_id or PLAN_SCOPE_ID,
                dependency_type=candidate.dependency_type,
                dependency_source_id=candidate.dependency_source_id,
                relation_type=candidate.relation_type,
                logical_group_id=group_ids.get(
                    candidate.proposed_logical_group_key or ""
                ),
                logical_operator=candidate.proposed_logical_operator,
                is_hard=bool(candidate.is_hard),
                criticality=candidate.proposed_criticality or "MEDIUM",
                confidence=candidate.confidence or 0.0,
                authority_level=candidate.authority_level or "unknown",
                valid_from=candidate.valid_from,
                valid_until=candidate.valid_until,
                source_version=candidate.source_version,
                snapshot_id=candidate.snapshot_id,
                invalidating_event_types=[],
                propagation_policy=_propagation_policy(candidate),
                extraction_method=(
                    f"{candidate.extractor_name}:{candidate.extractor_version}"
                ),
                validation_status=validation_status,
                review_status=review_status,
                current_status=current,
                invalidation_reason=(
                    ";".join(candidate.validation_reason_codes) or None
                    if current != "VALID"
                    else None
                ),
                schema_version=DEPENDENCY_SCHEMA_VERSION,
                created_at=candidate.created_at,
                updated_at=candidate.updated_at,
                source="canonical_dependency_compiler",
                provenance={
                    "candidate_id": candidate.candidate_id,
                    "source_path": candidate.source_contract_type,
                    "source_record_id": candidate.source_record_id,
                    "source_record_hash": candidate.source_hash,
                    "extractor_name": candidate.extractor_name,
                    "extractor_version": candidate.extractor_version,
                    "source_classification": candidate.source_classification,
                    "logical_group_key": candidate.proposed_logical_group_key,
                    "trace_id": candidate.provenance.get("trace_id"),
                    "run_id": candidate.provenance.get("run_id"),
                },
                metadata={},
            )
        )
    deduplicated = {item.dependency_id: item for item in result}
    return tuple(sorted(deduplicated.values(), key=lambda item: item.dependency_id))


__all__ = ["compile_plan_dependencies"]
