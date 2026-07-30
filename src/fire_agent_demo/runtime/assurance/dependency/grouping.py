"""Compile explicit AND/OR/NOT/THRESHOLD groups with stable identities."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..contracts.common import stable_hash
from ..graph.semantics import ThresholdSpec
from .contracts import DependencyCandidate, LogicalGroupRecord
from .enums import CandidateStatus, CompilerErrorType


def _member_key(candidate: DependencyCandidate) -> tuple[Any, ...]:
    return (
        candidate.plan_step_id,
        candidate.action_id,
        candidate.dependency_type,
        candidate.dependency_source_id,
        candidate.source_version,
        candidate.snapshot_id,
        candidate.relation_type,
    )


def compile_logical_groups(
    candidates: tuple[DependencyCandidate, ...],
) -> tuple[tuple[DependencyCandidate, ...], tuple[LogicalGroupRecord, ...]]:
    grouped: dict[str, list[DependencyCandidate]] = defaultdict(list)
    for candidate in candidates:
        if candidate.proposed_logical_group_key:
            grouped[candidate.proposed_logical_group_key].append(candidate)
    replacements: dict[str, DependencyCandidate] = {}
    records = []
    for key in sorted(grouped):
        members = sorted(grouped[key], key=lambda item: item.candidate_id)
        operators = {item.proposed_logical_operator for item in members}
        scopes = {(item.plan_step_id, item.action_id) for item in members}
        thresholds = {
            stable_hash(item.threshold_spec)
            if item.threshold_spec is not None
            else None
            for item in members
        }
        errors: set[str] = set()
        operator = sorted(operators)[0]
        if len(operators) != 1 or len(scopes) != 1:
            errors.add(CompilerErrorType.LOGICAL_GROUP_ERROR.value)
        if operator in {"AND", "OR"} and len(members) < 2:
            errors.add("LOGICAL_GROUP_TOO_SMALL")
        if operator == "THRESHOLD":
            if len(thresholds) != 1 or None in thresholds:
                errors.add("THRESHOLD_SPEC_MISMATCH")
            else:
                try:
                    ThresholdSpec.from_dict(members[0].threshold_spec or {})
                except Exception:
                    errors.add("THRESHOLD_SPEC_INVALID")
        semantic = {
            "plan_version_id": members[0].plan_version_id,
            "plan_step_id": members[0].plan_step_id,
            "action_id": members[0].action_id,
            "logical_operator": operator,
            "group_purpose": key,
            "members": sorted(_member_key(item) for item in members),
            "threshold_spec": members[0].threshold_spec,
            "source_versions": sorted(
                {item.source_version for item in members if item.source_version}
            ),
        }
        group_id = f"DGROUP_{stable_hash(semantic)[:24].upper()}"
        if errors:
            for member in members:
                reasons = set(member.validation_reason_codes) | errors
                replacements[member.candidate_id] = member.evolve(
                    candidate_status=CandidateStatus.REJECTED.value,
                    validation_reason_codes=tuple(sorted(reasons)),
                )
        records.append(
            LogicalGroupRecord(
                logical_group_id=group_id,
                logical_group_key=key,
                logical_operator=operator,
                plan_step_id=members[0].plan_step_id,
                action_id=members[0].action_id,
                member_candidate_ids=tuple(item.candidate_id for item in members),
                threshold_spec=members[0].threshold_spec,
                valid=not errors,
                error_codes=tuple(sorted(errors)),
            )
        )
    updated = tuple(
        sorted(
            (replacements.get(item.candidate_id, item) for item in candidates),
            key=lambda item: item.candidate_id,
        )
    )
    return updated, tuple(records)


__all__ = ["compile_logical_groups"]
