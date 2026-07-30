"""Version- and scope-sensitive candidate deduplication and conflict detection."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import DependencyCandidate
from .enums import CandidateStatus, CompilerErrorType


def deduplication_key(candidate: DependencyCandidate) -> tuple[Any, ...]:
    return (
        candidate.plan_version_id,
        candidate.plan_step_id,
        candidate.action_id,
        candidate.dependency_type,
        candidate.dependency_source_id,
        candidate.relation_type,
        candidate.proposed_logical_group_key,
        candidate.proposed_logical_operator,
        candidate.source_version,
        candidate.snapshot_id,
        candidate.valid_from,
        candidate.valid_until,
        candidate.authority_level,
        candidate.source_hash,
        candidate.proposed_status,
        candidate.is_hard,
    )


def conflict_key(candidate: DependencyCandidate) -> tuple[Any, ...]:
    return (
        candidate.plan_version_id,
        candidate.plan_step_id,
        candidate.action_id,
        candidate.dependency_type,
        candidate.dependency_source_id,
        candidate.source_version,
        candidate.snapshot_id,
        candidate.valid_from,
        candidate.valid_until,
    )


@dataclass(frozen=True, slots=True)
class DeduplicationResult:
    candidates: tuple[DependencyCandidate, ...]
    duplicate_candidate_ids: tuple[str, ...]
    conflicted_candidate_ids: tuple[str, ...]


def deduplicate_candidates(
    candidates: tuple[DependencyCandidate, ...],
) -> DeduplicationResult:
    representatives: dict[tuple[Any, ...], DependencyCandidate] = {}
    duplicates: list[str] = []
    for candidate in sorted(candidates, key=lambda item: item.candidate_id):
        key = deduplication_key(candidate)
        if key in representatives:
            duplicates.append(candidate.candidate_id)
            continue
        representatives[key] = candidate
    values = list(representatives.values())
    by_conflict: dict[tuple[Any, ...], list[int]] = {}
    for index, candidate in enumerate(values):
        by_conflict.setdefault(conflict_key(candidate), []).append(index)
    conflicted: set[str] = set()
    for indexes in by_conflict.values():
        group = [values[index] for index in indexes]
        relations = {item.relation_type for item in group}
        statuses = {item.proposed_status for item in group}
        hardness = {item.is_hard for item in group}
        hashes = {item.source_hash for item in group}
        authorities = {item.authority_level for item in group}
        operators = {
            (item.proposed_logical_group_key, item.proposed_logical_operator)
            for item in group
        }
        conflict = bool(
            ("SUPPORTS" in relations and relations & {"BLOCKS", "CONTRADICTS"})
            or ("VALID" in statuses and "INVALID" in statuses)
            or len(hardness) > 1
            or (len(hashes) > 1 and len(authorities) == 1)
            or len(operators) > 1
        )
        if not conflict:
            continue
        for index in indexes:
            item = values[index]
            reasons = set(item.validation_reason_codes)
            reasons.add(CompilerErrorType.CONFLICT_NOT_DETECTED.value)
            values[index] = item.evolve(
                proposed_status="CONFLICTED",
                candidate_status=CandidateStatus.CONFLICTED.value,
                validation_reason_codes=tuple(sorted(reasons)),
            )
            conflicted.add(values[index].candidate_id)
    return DeduplicationResult(
        candidates=tuple(sorted(values, key=lambda item: item.candidate_id)),
        duplicate_candidate_ids=tuple(sorted(duplicates)),
        conflicted_candidate_ids=tuple(sorted(conflicted)),
    )


__all__ = [
    "DeduplicationResult",
    "conflict_key",
    "deduplicate_candidates",
    "deduplication_key",
]
