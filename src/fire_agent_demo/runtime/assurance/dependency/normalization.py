"""Deterministic candidate normalization without semantic approval."""

from __future__ import annotations

from .contracts import DependencyCandidate, DependencySourceBundle
from .enums import CandidateStatus, CompilerErrorType


def normalize_candidates(
    candidates: tuple[DependencyCandidate, ...],
    *,
    source_bundle: DependencySourceBundle,
    plan_steps: tuple[dict, ...],
) -> tuple[DependencyCandidate, ...]:
    catalog_ids = {
        str(item.get("action_id"))
        for item in source_bundle.action_catalog
        if item.get("action_id")
    }
    steps_by_id = {str(item.get("step_id")): item for item in plan_steps}
    steps_by_action: dict[str, list[dict]] = {}
    for step in plan_steps:
        steps_by_action.setdefault(str(step.get("action_id")), []).append(step)
    normalized: list[DependencyCandidate] = []
    for candidate in candidates:
        action_id = candidate.action_id
        step_id = candidate.plan_step_id
        reasons = set(candidate.validation_reason_codes)
        warnings = set(candidate.warnings)
        status = candidate.candidate_status
        if action_id:
            action_id = source_bundle.aliases.get(action_id, action_id)
            if action_id not in catalog_ids:
                reasons.add(CompilerErrorType.ACTION_ALIAS_FAILURE.value)
                status = CandidateStatus.REJECTED.value
            if step_id is None:
                action_steps = steps_by_action.get(action_id, [])
                if len(action_steps) == 1:
                    step_id = str(action_steps[0]["step_id"])
                elif len(action_steps) > 1:
                    reasons.add("AMBIGUOUS_REPEATED_ACTION_SCOPE")
                    status = CandidateStatus.REJECTED.value
        if step_id:
            step = steps_by_id.get(step_id)
            if step is None:
                reasons.add("UNKNOWN_PLAN_STEP")
                status = CandidateStatus.REJECTED.value
            elif action_id and str(step.get("action_id")) != action_id:
                reasons.add("ACTION_STEP_SCOPE_MISMATCH")
                status = CandidateStatus.REJECTED.value
        if not candidate.dependency_source_id.strip():
            reasons.add(CompilerErrorType.MISSING_SOURCE_MAPPING.value)
            status = CandidateStatus.REJECTED.value
        if status == CandidateStatus.EXTRACTED.value:
            status = CandidateStatus.NORMALIZED.value
        normalized.append(
            candidate.evolve(
                action_id=action_id,
                plan_step_id=step_id,
                candidate_status=status,
                warnings=tuple(sorted(warnings)),
                validation_reason_codes=tuple(sorted(reasons)),
            )
        )
    return tuple(sorted(normalized, key=lambda item: item.candidate_id))


__all__ = ["normalize_candidates"]
