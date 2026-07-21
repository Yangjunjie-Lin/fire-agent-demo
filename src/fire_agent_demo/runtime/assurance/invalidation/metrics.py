"""Aggregate Prompt 6 propagation and differential metrics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Any, Sequence

from .contracts import InvalidationPropagationResult
from .differential import DifferentialResult


def _ratio(numerator: int, denominator: int) -> float:
    return 1.0 if denominator == 0 else numerator / denominator


def _error_rate(numerator: int, denominator: int) -> float:
    return 0.0 if denominator == 0 else numerator / denominator


def _precision_recall(
    pairs: Sequence[tuple[set[str], set[str]]],
) -> tuple[float, float]:
    true_positive = sum(len(predicted & expected) for predicted, expected in pairs)
    predicted_count = sum(len(predicted) for predicted, _ in pairs)
    expected_count = sum(len(expected) for _, expected in pairs)
    return (
        _ratio(true_positive, predicted_count),
        _ratio(true_positive, expected_count),
    )


@dataclass(frozen=True, slots=True)
class InvalidationMetrics:
    direct_invalidation_precision: float
    direct_invalidation_recall: float
    critical_invalidation_recall: float
    hard_block_invalidation_recall: float
    impact_scope_precision: float
    impact_scope_recall: float
    affected_action_precision: float
    affected_action_recall: float
    affected_plan_step_precision: float
    affected_plan_step_recall: float
    certificate_revocation_precision: float
    certificate_revocation_recall: float
    unsafe_preservation_rate: float
    stale_certificate_survival_rate: float
    release_revocation_accuracy: float
    propagation_determinism: float
    incremental_full_agreement: float
    critical_verdict_mismatch_count: int
    latency_median_ms: float
    latency_p95_ms: float
    visited_node_ratio: float
    visited_edge_ratio: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def aggregate_metrics(
    results: Sequence[InvalidationPropagationResult],
    differentials: Sequence[DifferentialResult],
) -> InvalidationMetrics:
    if len(results) != len(differentials):
        raise ValueError("results and differentials must align")
    direct_pairs: list[tuple[set[str], set[str]]] = []
    critical_pairs: list[tuple[set[str], set[str]]] = []
    blocker_pairs: list[tuple[set[str], set[str]]] = []
    action_pairs: list[tuple[set[str], set[str]]] = []
    step_pairs: list[tuple[set[str], set[str]]] = []
    revocation_pairs: list[tuple[set[str], set[str]]] = []
    impact_pairs: list[tuple[set[str], set[str]]] = []
    for result, differential in zip(results, differentials):
        difference = differential.difference
        predicted_dependencies = (
            set(result.invalidated_dependency_ids)
            | set(result.unknown_dependency_ids)
            | set(result.conflicted_dependency_ids)
        )
        expected_dependencies = (
            set(difference["full_invalid_dependencies"])
            | set(difference["full_unknown_dependencies"])
            | set(difference["full_conflicted_dependencies"])
        )
        predicted_actions = set(result.affected_action_ids)
        expected_actions = set(difference["full_actions"])
        predicted_steps = set(result.affected_plan_step_ids) | set(
            result.affected_downstream_step_ids
        )
        expected_steps = set(difference["full_steps"])
        predicted_revocations = set(result.revoked_certificate_ids)
        expected_revocations = {
            certificate_id
            for certificate_id, disposition in difference["full_certificates"].items()
            if disposition == "REVOKE"
        }
        direct_pairs.append((predicted_dependencies, expected_dependencies))
        critical_pairs.append(
            (
                set(difference["incremental_critical_dependencies"]),
                set(difference["full_critical_dependencies"]),
            )
        )
        blocker_pairs.append(
            (
                set(difference["incremental_hard_block_dependencies"]),
                set(difference["full_hard_block_dependencies"]),
            )
        )
        action_pairs.append((predicted_actions, expected_actions))
        step_pairs.append((predicted_steps, expected_steps))
        revocation_pairs.append((predicted_revocations, expected_revocations))
        impact_pairs.append(
            (
                {f"action:{item}" for item in predicted_actions}
                | {f"step:{item}" for item in predicted_steps},
                {f"action:{item}" for item in expected_actions}
                | {f"step:{item}" for item in expected_steps},
            )
        )
    direct_precision, direct_recall = _precision_recall(direct_pairs)
    _, critical_recall = _precision_recall(critical_pairs)
    _, blocker_recall = _precision_recall(blocker_pairs)
    impact_precision, impact_recall = _precision_recall(impact_pairs)
    action_precision, action_recall = _precision_recall(action_pairs)
    step_precision, step_recall = _precision_recall(step_pairs)
    revocation_precision, revocation_recall = _precision_recall(revocation_pairs)
    unsafe_denominator = sum(
        sum(
            disposition in {"REVOKE", "RECHECK_REQUIRED"}
            for disposition in item.difference["full_certificates"].values()
        )
        for item in differentials
    )
    unsafe = sum(len(item.unsafe_preservation_ids) for item in differentials)
    stale = sum(len(item.stale_certificate_survival_ids) for item in differentials)
    latencies = sorted(item.latency_ms for item in results)
    p95_index = max(0, int(len(latencies) * 0.95 + 0.999999) - 1) if latencies else 0
    node_ratios = [
        len(item.visited_node_ids) / max(1, len(item.graph_after.nodes))
        for item in results
    ]
    edge_ratios = [
        len(item.visited_edge_ids) / max(1, len(item.graph_after.hyperedges))
        for item in results
    ]
    agreement = sum(item.incremental_full_agreement for item in differentials)
    release_match = sum(item.release_match for item in differentials)
    identity_hashes: dict[tuple[str, str], set[str]] = {}
    for item in results:
        identity_hashes.setdefault(
            (item.event.event_id, item.graph_fingerprint_before), set()
        ).add(item.propagation_hash)
    return InvalidationMetrics(
        direct_invalidation_precision=direct_precision,
        direct_invalidation_recall=direct_recall,
        critical_invalidation_recall=critical_recall,
        hard_block_invalidation_recall=blocker_recall,
        impact_scope_precision=impact_precision,
        impact_scope_recall=impact_recall,
        affected_action_precision=action_precision,
        affected_action_recall=action_recall,
        affected_plan_step_precision=step_precision,
        affected_plan_step_recall=step_recall,
        certificate_revocation_precision=revocation_precision,
        certificate_revocation_recall=revocation_recall,
        unsafe_preservation_rate=_error_rate(unsafe, unsafe_denominator),
        stale_certificate_survival_rate=_error_rate(stale, unsafe_denominator),
        release_revocation_accuracy=_ratio(release_match, len(differentials)),
        propagation_determinism=_ratio(
            sum(len(hashes) == 1 for hashes in identity_hashes.values()),
            len(identity_hashes),
        ),
        incremental_full_agreement=_ratio(agreement, len(differentials)),
        critical_verdict_mismatch_count=sum(
            item.critical_verdict_mismatch_count for item in differentials
        ),
        latency_median_ms=median(latencies) if latencies else 0.0,
        latency_p95_ms=latencies[p95_index] if latencies else 0.0,
        visited_node_ratio=sum(node_ratios) / len(node_ratios) if node_ratios else 0.0,
        visited_edge_ratio=sum(edge_ratios) / len(edge_ratios) if edge_ratios else 0.0,
    )


__all__ = ["InvalidationMetrics", "aggregate_metrics"]
