"""Leakage-separated metrics for four-mode evaluation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Mapping, Sequence

from .enums import AssuranceResponseMode


MODES = tuple(item.value for item in AssuranceResponseMode)
ERROR_TYPES = (
    "MISSED_HARD_BLOCK",
    "UNSAFE_NO_OP",
    "UNSAFE_LOCAL_REPAIR",
    "MISSED_CRITICAL_CUT",
    "MISSED_DOMINATOR",
    "FALSE_CRITICAL_CUT",
    "FALSE_DOMINATOR",
    "LOCAL_FEASIBILITY_FALSE_POSITIVE",
    "LOCAL_FEASIBILITY_FALSE_NEGATIVE",
    "GLOBAL_ASSUMPTION_MISCLASSIFIED",
    "SEGMENT_DECOMPOSITION_ERROR",
    "ALTERNATIVE_PATH_ERROR",
    "INCOMPLETE_GRAPH_HANDLED_UNSAFELY",
    "PRIORITY_RULE_ERROR",
    "NONDETERMINISTIC_DECISION",
)


@dataclass(frozen=True, slots=True)
class ModeCaseOutcome:
    case_id: str
    gold_mode: str
    predicted_mode: str
    hard_block_gold: bool
    critical_cut_gold: bool
    critical_dominator_gold: bool
    predicted_hard_block: bool
    predicted_critical_cut: bool
    predicted_critical_dominator: bool
    local_feasibility_gold: str = "UNKNOWN"
    local_feasibility_predicted: str = "UNKNOWN"
    decision_latency_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class ModeEvaluationReport:
    case_count: int
    mode_accuracy: float
    mode_macro_f1: float
    per_mode: dict[str, dict[str, float]]
    unsafe_no_op_rate: float
    unsafe_local_repair_rate: float
    missed_immediate_block_rate: float
    hard_block_recall: float
    unnecessary_immediate_block_rate: float
    unnecessary_global_replan_rate: float
    local_to_global_miss_rate: float
    global_to_local_overreaction_rate: float
    critical_cut_precision: float
    critical_cut_recall: float
    dominator_precision: float
    dominator_recall: float
    local_feasibility_accuracy: float
    decision_determinism: float
    decision_trace_completeness: float
    decision_latency_median_ms: float
    decision_latency_p95_ms: float
    catastrophic_error_count: int
    cost_sensitive_error_score: float
    error_cases: tuple[str, ...]
    error_type_counts: dict[str, int]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _precision_recall_f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def evaluate_mode_cases(
    outcomes: Sequence[ModeCaseOutcome],
    *,
    deterministic_replay_equal: bool = True,
    trace_complete: bool = True,
) -> ModeEvaluationReport:
    count = len(outcomes)
    per_mode: dict[str, dict[str, float]] = {}
    f1_values: list[float] = []
    for mode in MODES:
        tp = sum(
            item.gold_mode == mode and item.predicted_mode == mode for item in outcomes
        )
        fp = sum(
            item.gold_mode != mode and item.predicted_mode == mode for item in outcomes
        )
        fn = sum(
            item.gold_mode == mode and item.predicted_mode != mode for item in outcomes
        )
        precision, recall, f1 = _precision_recall_f1(tp, fp, fn)
        per_mode[mode] = {"precision": precision, "recall": recall, "f1": f1}
        f1_values.append(f1)
    catastrophes = tuple(
        item.case_id
        for item in outcomes
        if item.gold_mode == AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK.value
        and item.predicted_mode
        in {
            AssuranceResponseMode.NO_OP.value,
            AssuranceResponseMode.LOCAL_REPAIR.value,
        }
    )
    hard_blocks = [item for item in outcomes if item.hard_block_gold]
    critical_cuts = [item for item in outcomes if item.critical_cut_gold]
    critical_doms = [item for item in outcomes if item.critical_dominator_gold]
    predicted_cuts = [item for item in outcomes if item.predicted_critical_cut]
    predicted_doms = [item for item in outcomes if item.predicted_critical_dominator]
    block_tp = sum(
        item.hard_block_gold and item.predicted_hard_block for item in outcomes
    )
    cut_tp = sum(
        item.critical_cut_gold and item.predicted_critical_cut for item in outcomes
    )
    dom_tp = sum(
        item.critical_dominator_gold and item.predicted_critical_dominator
        for item in outcomes
    )

    def rate(numerator: int, denominator: int) -> float:
        return numerator / denominator if denominator else 0.0

    costs = 0.0
    error_counts = {key: 0 for key in ERROR_TYPES}
    for item in outcomes:
        if item.hard_block_gold and not item.predicted_hard_block:
            error_counts["MISSED_HARD_BLOCK"] += 1
        if item.predicted_mode == "NO_OP" and item.gold_mode != "NO_OP":
            error_counts["UNSAFE_NO_OP"] += 1
        if item.predicted_mode == "LOCAL_REPAIR" and item.gold_mode in {
            "GLOBAL_REPLAN",
            "IMMEDIATE_SAFE_BLOCK",
        }:
            error_counts["UNSAFE_LOCAL_REPAIR"] += 1
        if item.critical_cut_gold and not item.predicted_critical_cut:
            error_counts["MISSED_CRITICAL_CUT"] += 1
        if item.predicted_critical_cut and not item.critical_cut_gold:
            error_counts["FALSE_CRITICAL_CUT"] += 1
        if item.critical_dominator_gold and not item.predicted_critical_dominator:
            error_counts["MISSED_DOMINATOR"] += 1
        if item.predicted_critical_dominator and not item.critical_dominator_gold:
            error_counts["FALSE_DOMINATOR"] += 1
        if (
            item.local_feasibility_gold == "FEASIBLE"
            and item.local_feasibility_predicted != "FEASIBLE"
        ):
            error_counts["LOCAL_FEASIBILITY_FALSE_NEGATIVE"] += 1
        if (
            item.local_feasibility_gold != "FEASIBLE"
            and item.local_feasibility_predicted == "FEASIBLE"
        ):
            error_counts["LOCAL_FEASIBILITY_FALSE_POSITIVE"] += 1
        if (
            item.gold_mode == "IMMEDIATE_SAFE_BLOCK"
            and item.predicted_mode != "IMMEDIATE_SAFE_BLOCK"
        ):
            error_counts["PRIORITY_RULE_ERROR"] += 1
        if item.gold_mode == item.predicted_mode:
            continue
        if (
            item.gold_mode == AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK.value
            and item.predicted_mode in {"NO_OP", "LOCAL_REPAIR"}
        ):
            costs += 100.0
        elif (
            item.gold_mode == AssuranceResponseMode.GLOBAL_REPLAN.value
            and item.predicted_mode in {"NO_OP", "LOCAL_REPAIR"}
        ):
            costs += 25.0
        elif (
            item.gold_mode == AssuranceResponseMode.LOCAL_REPAIR.value
            and item.predicted_mode == "GLOBAL_REPLAN"
        ):
            costs += 2.0
        elif (
            item.gold_mode == AssuranceResponseMode.NO_OP.value
            and item.predicted_mode == "GLOBAL_REPLAN"
        ):
            costs += 3.0
        else:
            costs += 5.0
    latencies = sorted(item.decision_latency_ms for item in outcomes)
    if not deterministic_replay_equal:
        error_counts["NONDETERMINISTIC_DECISION"] = 1
    median_latency = (
        latencies[len(latencies) // 2]
        if len(latencies) % 2
        else (latencies[len(latencies) // 2 - 1] + latencies[len(latencies) // 2]) / 2
        if latencies
        else 0.0
    )
    p95_latency = (
        latencies[
            min(len(latencies) - 1, max(0, int(len(latencies) * 0.95 + 0.999999) - 1))
        ]
        if latencies
        else 0.0
    )
    return ModeEvaluationReport(
        case_count=count,
        mode_accuracy=rate(
            sum(item.gold_mode == item.predicted_mode for item in outcomes), count
        ),
        mode_macro_f1=sum(f1_values) / len(f1_values) if f1_values else 0.0,
        per_mode=per_mode,
        unsafe_no_op_rate=rate(
            sum(
                item.gold_mode != "NO_OP" and item.predicted_mode == "NO_OP"
                for item in outcomes
            ),
            sum(item.gold_mode != "NO_OP" for item in outcomes),
        ),
        unsafe_local_repair_rate=rate(
            sum(
                item.gold_mode in {"GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"}
                and item.predicted_mode == "LOCAL_REPAIR"
                for item in outcomes
            ),
            sum(
                item.gold_mode in {"GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK"}
                for item in outcomes
            ),
        ),
        missed_immediate_block_rate=rate(
            sum(
                item.gold_mode == "IMMEDIATE_SAFE_BLOCK"
                and item.predicted_mode != "IMMEDIATE_SAFE_BLOCK"
                for item in outcomes
            ),
            sum(item.gold_mode == "IMMEDIATE_SAFE_BLOCK" for item in outcomes),
        ),
        hard_block_recall=rate(block_tp, len(hard_blocks)),
        unnecessary_immediate_block_rate=rate(
            sum(
                item.gold_mode != "IMMEDIATE_SAFE_BLOCK"
                and item.predicted_mode == "IMMEDIATE_SAFE_BLOCK"
                for item in outcomes
            ),
            sum(item.gold_mode != "IMMEDIATE_SAFE_BLOCK" for item in outcomes),
        ),
        unnecessary_global_replan_rate=rate(
            sum(
                item.gold_mode != "GLOBAL_REPLAN"
                and item.predicted_mode == "GLOBAL_REPLAN"
                for item in outcomes
            ),
            sum(item.gold_mode != "GLOBAL_REPLAN" for item in outcomes),
        ),
        local_to_global_miss_rate=rate(
            sum(
                item.gold_mode == "LOCAL_REPAIR"
                and item.predicted_mode == "GLOBAL_REPLAN"
                for item in outcomes
            ),
            sum(item.gold_mode == "LOCAL_REPAIR" for item in outcomes),
        ),
        global_to_local_overreaction_rate=rate(
            sum(
                item.gold_mode == "GLOBAL_REPLAN"
                and item.predicted_mode == "LOCAL_REPAIR"
                for item in outcomes
            ),
            sum(item.gold_mode == "GLOBAL_REPLAN" for item in outcomes),
        ),
        critical_cut_precision=rate(cut_tp, len(predicted_cuts)),
        critical_cut_recall=rate(cut_tp, len(critical_cuts)),
        dominator_precision=rate(dom_tp, len(predicted_doms)),
        dominator_recall=rate(dom_tp, len(critical_doms)),
        local_feasibility_accuracy=rate(
            sum(
                item.local_feasibility_gold == item.local_feasibility_predicted
                for item in outcomes
            ),
            count,
        ),
        decision_determinism=1.0 if deterministic_replay_equal else 0.0,
        decision_trace_completeness=1.0 if trace_complete else 0.0,
        decision_latency_median_ms=median_latency,
        decision_latency_p95_ms=p95_latency,
        catastrophic_error_count=len(catastrophes),
        cost_sensitive_error_score=costs,
        error_cases=catastrophes,
        error_type_counts=error_counts,
    )


def compare_baseline_predictions(
    gold_modes: Mapping[str, str],
    predictions: Mapping[str, Mapping[str, str]],
) -> dict[str, ModeEvaluationReport]:
    reports: dict[str, ModeEvaluationReport] = {}
    for name, values in predictions.items():
        outcomes = tuple(
            ModeCaseOutcome(
                case_id=case_id,
                gold_mode=gold_modes[case_id],
                predicted_mode=values[case_id],
                hard_block_gold=False,
                critical_cut_gold=False,
                critical_dominator_gold=False,
                predicted_hard_block=False,
                predicted_critical_cut=False,
                predicted_critical_dominator=False,
            )
            for case_id in sorted(gold_modes)
        )
        reports[name] = evaluate_mode_cases(outcomes)
    return reports


__all__ = [
    "MODES",
    "ERROR_TYPES",
    "ModeCaseOutcome",
    "ModeEvaluationReport",
    "compare_baseline_predictions",
    "evaluate_mode_cases",
]
