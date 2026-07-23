"""Deterministic criticality compilation; no model scoring."""

from __future__ import annotations

from .contracts import DependencyCandidate
from .enums import DependencyCriticality


def compile_criticality(
    candidates: tuple[DependencyCandidate, ...],
) -> tuple[DependencyCandidate, ...]:
    result = []
    for candidate in candidates:
        criticality = candidate.proposed_criticality
        if candidate.relation_type in {"BLOCKS", "CONTRADICTS"} and candidate.is_hard:
            criticality = DependencyCriticality.CRITICAL.value
        elif candidate.dependency_type == "RELEASE_OBLIGATION":
            criticality = DependencyCriticality.CRITICAL.value
        elif candidate.dependency_type == "CONFIRMATION" and candidate.is_hard:
            criticality = DependencyCriticality.CRITICAL.value
        elif candidate.is_hard:
            criticality = DependencyCriticality.CRITICAL.value
        elif criticality is None:
            criticality = DependencyCriticality.MEDIUM.value
        result.append(candidate.evolve(proposed_criticality=criticality))
    return tuple(sorted(result, key=lambda item: item.candidate_id))


__all__ = ["compile_criticality"]
