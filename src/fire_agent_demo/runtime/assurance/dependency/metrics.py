"""Leakage-resistant semantic dependency evaluation metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from .completeness import candidate_semantic_key
from .contracts import DependencyCandidate, DependencyExpectation
from .enums import CandidateStatus


def _ratio(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else numerator / denominator


@dataclass(frozen=True, slots=True)
class DependencyEvaluationMetrics:
    dependency_precision: float
    dependency_recall: float
    critical_dependency_precision: float
    critical_dependency_recall: float
    hard_blocker_precision: float
    hard_blocker_recall: float
    relation_type_accuracy: float
    dependency_type_accuracy: float
    logical_group_accuracy: float
    status_accuracy: float
    temporal_validity_accuracy: float
    authority_validation_accuracy: float
    duplicate_rate: float
    conflict_detection_recall: float
    per_action_completeness: dict[str, float]
    false_positive_keys: tuple[tuple[Any, ...], ...]
    false_negative_keys: tuple[tuple[Any, ...], ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_dependencies(
    expected: tuple[DependencyExpectation, ...],
    candidates: tuple[DependencyCandidate, ...],
) -> DependencyEvaluationMetrics:
    predicted = tuple(
        item
        for item in candidates
        if item.candidate_status != CandidateStatus.REJECTED.value
    )
    expected_by_key = {item.semantic_key(): item for item in expected}
    predicted_by_key = {candidate_semantic_key(item): item for item in predicted}
    expected_keys = set(expected_by_key)
    predicted_keys = set(predicted_by_key)
    true_keys = expected_keys & predicted_keys
    critical_expected = {item.semantic_key() for item in expected if item.is_critical}
    critical_predicted = {
        candidate_semantic_key(item)
        for item in predicted
        if item.proposed_criticality == "CRITICAL"
    }
    blocker_expected = {
        item.semantic_key() for item in expected if item.is_hard_blocker
    }
    blocker_predicted = {
        candidate_semantic_key(item)
        for item in predicted
        if item.is_hard and item.relation_type in {"BLOCKS", "CONTRADICTS"}
    }

    def exact_field_accuracy(expected_field: str, predicted_field: str) -> float:
        return _ratio(
            sum(
                getattr(expected_by_key[key], expected_field)
                == getattr(predicted_by_key[key], predicted_field)
                for key in true_keys
            ),
            len(true_keys),
        )

    action_expectations: dict[str, set[tuple[Any, ...]]] = {}
    for item in expected:
        if item.action_id:
            action_expectations.setdefault(item.action_id, set()).add(
                item.semantic_key()
            )
    per_action = {
        action_id: _ratio(len(keys & predicted_keys), len(keys))
        for action_id, keys in sorted(action_expectations.items())
    }
    expected_conflicts = {
        item.semantic_key() for item in expected if item.expected_status == "CONFLICTED"
    }
    detected_conflicts = {
        candidate_semantic_key(item)
        for item in predicted
        if item.candidate_status == CandidateStatus.CONFLICTED.value
        or item.proposed_status == "CONFLICTED"
    }
    duplicate_count = len(predicted) - len(predicted_keys)
    return DependencyEvaluationMetrics(
        dependency_precision=_ratio(len(true_keys), len(predicted_keys)),
        dependency_recall=_ratio(len(true_keys), len(expected_keys)),
        critical_dependency_precision=_ratio(
            len(critical_predicted & critical_expected), len(critical_predicted)
        ),
        critical_dependency_recall=_ratio(
            len(critical_predicted & critical_expected), len(critical_expected)
        ),
        hard_blocker_precision=_ratio(
            len(blocker_predicted & blocker_expected), len(blocker_predicted)
        ),
        hard_blocker_recall=_ratio(
            len(blocker_predicted & blocker_expected), len(blocker_expected)
        ),
        relation_type_accuracy=exact_field_accuracy("relation_type", "relation_type"),
        dependency_type_accuracy=exact_field_accuracy(
            "dependency_type", "dependency_type"
        ),
        logical_group_accuracy=_ratio(
            sum(
                expected_by_key[key].logical_operator
                == predicted_by_key[key].proposed_logical_operator
                and expected_by_key[key].logical_group_key
                == predicted_by_key[key].proposed_logical_group_key
                for key in true_keys
            ),
            len(true_keys),
        ),
        status_accuracy=exact_field_accuracy("expected_status", "proposed_status"),
        temporal_validity_accuracy=exact_field_accuracy(
            "expected_temporal_status", "temporal_validation_status"
        ),
        authority_validation_accuracy=exact_field_accuracy(
            "expected_authority_classification", "source_classification"
        ),
        duplicate_rate=0.0 if not predicted else duplicate_count / len(predicted),
        conflict_detection_recall=_ratio(
            len(expected_conflicts & detected_conflicts), len(expected_conflicts)
        ),
        per_action_completeness=per_action,
        false_positive_keys=tuple(sorted(predicted_keys - expected_keys, key=str)),
        false_negative_keys=tuple(sorted(expected_keys - predicted_keys, key=str)),
    )


__all__ = ["DependencyEvaluationMetrics", "evaluate_dependencies"]
