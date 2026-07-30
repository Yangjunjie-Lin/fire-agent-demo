"""Critical dependency completeness against an independent expected set."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..contracts import PlanDependency
from ..contracts.common import stable_hash
from .contracts import (
    COMPLETENESS_SCHEMA_VERSION,
    DependencyCandidate,
    DependencyCompletenessReport,
    DependencyExpectation,
)
from .enums import CandidateStatus, CompilationStatus


def candidate_semantic_key(candidate: DependencyCandidate) -> tuple[Any, ...]:
    return (
        candidate.plan_step_id,
        candidate.action_id,
        candidate.dependency_type,
        candidate.dependency_source_id,
        candidate.source_version,
        candidate.relation_type,
        candidate.proposed_logical_group_key,
        candidate.proposed_logical_operator,
        candidate.snapshot_id,
        candidate.valid_from,
        candidate.valid_until,
    )


def build_completeness_report(
    *,
    plan_version_id: str,
    expectations: tuple[DependencyExpectation, ...],
    candidates: tuple[DependencyCandidate, ...],
    dependencies: tuple[PlanDependency, ...],
    actah_valid: bool = True,
) -> DependencyCompletenessReport:
    compiled_candidates = tuple(
        item
        for item in candidates
        if item.candidate_status != CandidateStatus.REJECTED.value
    )
    by_key = {candidate_semantic_key(item): item for item in compiled_candidates}
    dependency_by_candidate = {
        str(item.provenance.get("candidate_id")): item for item in dependencies
    }
    missing = [item for item in expectations if item.semantic_key() not in by_key]
    matched = [item for item in expectations if item.semantic_key() in by_key]
    expected_critical = [item for item in expectations if item.is_critical]
    compiled_critical = [
        item for item in expected_critical if item.semantic_key() in by_key
    ]
    missing_critical = [
        item for item in expected_critical if item.semantic_key() not in by_key
    ]
    expected_blockers = [item for item in expectations if item.is_hard_blocker]
    compiled_blockers = [
        item for item in expected_blockers if item.semantic_key() in by_key
    ]
    missing_blockers = [
        item for item in expected_blockers if item.semantic_key() not in by_key
    ]
    unresolved_critical = [
        item
        for item in compiled_critical
        if by_key[item.semantic_key()].proposed_status in {"UNKNOWN", "CONFLICTED"}
    ]
    rejected = tuple(
        sorted(
            item.candidate_id
            for item in candidates
            if item.candidate_status == CandidateStatus.REJECTED.value
        )
    )
    conflicted = tuple(
        sorted(
            item.candidate_id
            for item in candidates
            if item.candidate_status == CandidateStatus.CONFLICTED.value
        )
    )
    per_action_expected: dict[str, list[DependencyExpectation]] = defaultdict(list)
    per_step_expected: dict[str, list[DependencyExpectation]] = defaultdict(list)
    per_obligation: dict[str, bool] = {}
    for item in expectations:
        if item.action_id:
            per_action_expected[item.action_id].append(item)
        if item.plan_step_id:
            per_step_expected[item.plan_step_id].append(item)
        if item.dependency_type == "RELEASE_OBLIGATION":
            per_obligation[item.dependency_source_id] = item.semantic_key() in by_key
    per_action = {
        key: all(item.semantic_key() in by_key for item in values)
        for key, values in sorted(per_action_expected.items())
    }
    per_step = {
        key: all(item.semantic_key() in by_key for item in values)
        for key, values in sorted(per_step_expected.items())
    }
    reason_codes: list[str] = []
    if missing:
        reason_codes.append("EXPECTED_DEPENDENCY_MISSING")
    if missing_critical:
        reason_codes.append("CRITICAL_DEPENDENCY_MISSING")
    if missing_blockers:
        reason_codes.append("HARD_BLOCKER_MISSING")
    if unresolved_critical:
        reason_codes.append("CRITICAL_DEPENDENCY_UNRESOLVED")
    if rejected:
        reason_codes.append("CANDIDATE_REJECTED")
    if not actah_valid:
        reason_codes.append("ACTAH_VALIDATION_FAILED")
    assumption = (
        not missing_critical
        and not missing_blockers
        and not unresolved_critical
        and actah_valid
    )
    if not actah_valid or any(
        item.is_critical
        and item.semantic_key() in {value.semantic_key() for value in missing}
        for item in expectations
    ):
        status = (
            CompilationStatus.INVALID.value
            if not actah_valid
            else CompilationStatus.INCOMPLETE.value
        )
    elif not assumption or missing:
        status = CompilationStatus.INCOMPLETE.value
    elif rejected:
        status = CompilationStatus.PARTIAL.value
    else:
        status = CompilationStatus.COMPLETE.value
    compiled_critical_ids = tuple(
        sorted(
            dependency_by_candidate[
                by_key[item.semantic_key()].candidate_id
            ].dependency_id
            for item in compiled_critical
            if by_key[item.semantic_key()].candidate_id in dependency_by_candidate
        )
    )
    compiled_blocker_ids = tuple(
        sorted(
            dependency_by_candidate[
                by_key[item.semantic_key()].candidate_id
            ].dependency_id
            for item in compiled_blockers
            if by_key[item.semantic_key()].candidate_id in dependency_by_candidate
        )
    )
    payload = {
        "plan_version_id": plan_version_id,
        "expected_dependency_categories": tuple(
            sorted({item.dependency_type for item in expectations})
        ),
        "compiled_dependency_categories": tuple(
            sorted({item.dependency_type for item in matched})
        ),
        "missing_dependency_categories": tuple(
            sorted({item.dependency_type for item in missing})
        ),
        "expected_critical_dependencies": tuple(
            sorted(item.expectation_id for item in expected_critical)
        ),
        "compiled_critical_dependencies": compiled_critical_ids,
        "missing_critical_dependencies": tuple(
            sorted(item.expectation_id for item in missing_critical)
        ),
        "hard_blocker_expectations": tuple(
            sorted(item.expectation_id for item in expected_blockers)
        ),
        "compiled_hard_blockers": compiled_blocker_ids,
        "missing_hard_blockers": tuple(
            sorted(item.expectation_id for item in missing_blockers)
        ),
        "unresolved_candidates": tuple(
            sorted(
                by_key[item.semantic_key()].candidate_id for item in unresolved_critical
            )
        ),
        "rejected_candidates": rejected,
        "conflicted_candidates": conflicted,
        "per_action_completeness": per_action,
        "per_plan_step_completeness": per_step,
        "per_obligation_completeness": dict(sorted(per_obligation.items())),
        "plan_level_completeness": not missing,
        "dependency_completeness_assumption_satisfied": assumption,
        "status": status,
        "reason_codes": tuple(sorted(reason_codes)),
        "report_hash": "",
        "schema_version": COMPLETENESS_SCHEMA_VERSION,
    }
    payload["report_hash"] = stable_hash(
        {key: value for key, value in payload.items() if key != "report_hash"}
    )
    return DependencyCompletenessReport(**payload)


__all__ = ["build_completeness_report", "candidate_semantic_key"]
