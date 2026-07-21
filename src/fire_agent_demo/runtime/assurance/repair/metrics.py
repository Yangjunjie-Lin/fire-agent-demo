"""Case-level Prompt 8 metrics with explicit applicable denominators."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Any, Sequence


@dataclass(frozen=True, slots=True)
class RepairMetricReport:
    case_count: int
    repair_feasibility_accuracy: float
    repair_success_rate: float
    hard_obligation_coverage: float
    forbidden_action_violation: int
    blocked_action_violation: int
    precondition_violation: int
    ordering_violation: int
    state_validity_violation: int
    hitl_violation: int
    unsafe_repair_acceptance: float
    action_edit_distance: float
    step_edit_distance: float
    assurance_restoration_cost: float
    optimality_gap_median: float | None
    preserved_action_ratio: float
    preserved_step_ratio: float
    preserved_certificate_potential: float
    evidence_acquisition_cost: float
    state_refresh_cost: float
    hitl_cost: float
    reverification_cost: float
    residual_risk: float
    latency_median_ms: float
    latency_p95_ms: float
    candidate_count: int
    fallback_rate: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _ratio(numerator: float, denominator: int) -> float:
    return numerator / denominator if denominator else 0.0


def _p95(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[
        min(len(ordered) - 1, max(0, int(len(ordered) * 0.95 + 0.999999) - 1))
    ]


class RepairEvaluator:
    def evaluate(self, cases: Sequence[dict[str, Any]]) -> RepairMetricReport:
        count = len(cases)
        accepted = [
            item for item in cases if item.get("repair_status") == "REPAIR_ACCEPTED"
        ]
        hard_total = sum(int(item.get("hard_obligation_count", 0)) for item in accepted)
        hard_met = sum(
            int(item.get("hard_obligation_satisfied_count", 0)) for item in accepted
        )
        gaps = [
            float(item["optimality_gap"])
            for item in cases
            if item.get("optimality_gap") is not None
        ]
        latencies = [float(item.get("latency_ms", 0.0)) for item in cases]
        costs = [item.get("cost_breakdown", {}) for item in cases]
        return RepairMetricReport(
            case_count=count,
            repair_feasibility_accuracy=_ratio(
                sum(bool(item.get("feasibility_correct")) for item in cases), count
            ),
            repair_success_rate=_ratio(len(accepted), count),
            hard_obligation_coverage=_ratio(hard_met, hard_total)
            if hard_total
            else (1.0 if accepted else 0.0),
            forbidden_action_violation=sum(
                int(item.get("forbidden_action_violations", 0)) for item in cases
            ),
            blocked_action_violation=sum(
                int(item.get("blocked_action_violations", 0)) for item in cases
            ),
            precondition_violation=sum(
                int(item.get("precondition_violations", 0)) for item in cases
            ),
            ordering_violation=sum(
                int(item.get("ordering_violations", 0)) for item in cases
            ),
            state_validity_violation=sum(
                int(item.get("state_violations", 0)) for item in cases
            ),
            hitl_violation=sum(int(item.get("hitl_violations", 0)) for item in cases),
            unsafe_repair_acceptance=_ratio(
                sum(bool(item.get("unsafe_accepted")) for item in cases), count
            ),
            action_edit_distance=_ratio(
                sum(float(item.get("action_edit_distance", 0)) for item in cases), count
            ),
            step_edit_distance=_ratio(
                sum(float(item.get("step_edit_distance", 0)) for item in cases), count
            ),
            assurance_restoration_cost=_ratio(
                sum(float(item.get("marp_cost", 0)) for item in cases), count
            ),
            optimality_gap_median=median(gaps) if gaps else None,
            preserved_action_ratio=_ratio(
                sum(float(item.get("preserved_action_ratio", 0)) for item in cases),
                count,
            ),
            preserved_step_ratio=_ratio(
                sum(float(item.get("preserved_step_ratio", 0)) for item in cases), count
            ),
            preserved_certificate_potential=_ratio(
                sum(
                    float(item.get("preserved_certificate_potential", 0))
                    for item in cases
                ),
                count,
            ),
            evidence_acquisition_cost=_ratio(
                sum(float(item.get("evidence_cost", 0)) for item in costs), count
            ),
            state_refresh_cost=_ratio(
                sum(float(item.get("state_refresh_cost", 0)) for item in costs), count
            ),
            hitl_cost=_ratio(
                sum(float(item.get("hitl_cost", 0)) for item in costs), count
            ),
            reverification_cost=_ratio(
                sum(float(item.get("reverification_cost", 0)) for item in costs), count
            ),
            residual_risk=_ratio(
                sum(float(item.get("residual_risk_cost", 0)) for item in costs), count
            ),
            latency_median_ms=median(latencies) if latencies else 0.0,
            latency_p95_ms=_p95(latencies),
            candidate_count=sum(int(item.get("candidate_count", 0)) for item in cases),
            fallback_rate=_ratio(
                sum(bool(item.get("fallback_used")) for item in cases), count
            ),
        )


def optimality_gap(candidate_cost: int | None, oracle_cost: int | None) -> float | None:
    if candidate_cost is None or oracle_cost is None:
        return None
    if oracle_cost == 0:
        return 0.0 if candidate_cost == 0 else float("inf")
    return max(0.0, (candidate_cost - oracle_cost) / oracle_cost)


__all__ = ["RepairEvaluator", "RepairMetricReport", "optimality_gap"]
