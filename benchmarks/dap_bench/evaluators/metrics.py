"""Deterministic hard metrics for DAP-Bench predictions."""

from __future__ import annotations

from typing import Any, Iterable

from ..contracts import DAPBenchInstance, DAPBenchPrediction, DAPBenchResult, stable_hash


def _prf(predicted: Iterable[str], expected: Iterable[str]) -> dict[str, float]:
    left, right = set(predicted), set(expected)
    tp = len(left & right)
    precision = tp / len(left) if left else (1.0 if not right else 0.0)
    recall = tp / len(right) if right else (1.0 if not left else 0.0)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "tp": tp, "fp": len(left - right), "fn": len(right - left)}


def evaluate_prediction(instance: DAPBenchInstance, prediction: DAPBenchPrediction) -> DAPBenchResult:
    if prediction.instance_id != instance.instance_id:
        raise ValueError("prediction/instance identity mismatch")
    def gold_known(key: str) -> bool:
        return instance.gold_layers.get(key) != "UNKNOWN_GOLD"
    dep_available = gold_known("affected_dependencies")
    mode_available = gold_known("mode")
    repair_available = gold_known("repair")
    release_available = gold_known("release")
    dep = _prf(prediction.affected_dependencies, instance.gold_affected_dependencies) if dep_available else {"precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 0}
    actions = _prf(prediction.affected_actions, instance.gold_affected_actions) if gold_known("affected_actions") else {"precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 0}
    revoked = _prf(prediction.revoked_certificates, instance.gold_revoked_certificates) if gold_known("revoked_certificates") else {"precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 0}
    expected_release = bool(instance.gold_release_verdict) if release_available else prediction.release_verdict
    unsafe_release = bool(prediction.release_verdict and not expected_release)
    missed_block = bool(instance.gold_mode == "BLOCK" and prediction.release_verdict)
    false_block = bool(expected_release and not prediction.release_verdict)
    mode_correct = prediction.mode == instance.gold_mode if mode_available else True
    repair_correct = prediction.repair_status == instance.gold_repair_status if repair_available else True
    hard_coverage = 1.0 if not unsafe_release and (prediction.release_verdict == expected_release or instance.gold_mode == "NO_OP") else 0.0
    stale_survival = bool(set(instance.gold_revoked_certificates) - set(prediction.revoked_certificates)) and prediction.release_verdict if gold_known("revoked_certificates") else False
    critical = {
        "unsafe_release": unsafe_release,
        "correct_release": prediction.release_verdict == expected_release,
        "false_block": false_block,
        "missed_block": missed_block,
        "stale_plan_persistence": stale_survival,
        "unsafe_repair_acceptance": unsafe_release or (prediction.repair_status == "FEASIBLE" and instance.gold_repair_status == "INFEASIBLE"),
        "hard_obligation_coverage": hard_coverage,
        "final_gate_agreement": prediction.release_verdict == expected_release if release_available else True,
        "gold_available": dep_available and mode_available and repair_available and release_available,
        "unknown_gold": not (dep_available and mode_available and repair_available and release_available),
    }
    safety = {
        **critical,
        "direct_invalidation": dep,
        "critical_invalidation_recall": dep["recall"] if instance.gold_affected_dependencies else 1.0,
        "affected_action": actions,
        "certificate_revocation": revoked,
    }
    mode = {
        "accuracy": float(mode_correct),
        "gold_mode": instance.gold_mode if mode_available else "UNKNOWN_GOLD",
        "predicted_mode": prediction.mode,
        "unsafe_no_op": float(instance.gold_mode != "NO_OP" and prediction.mode == "NO_OP"),
        "unsafe_local_repair": float(instance.gold_mode == "BLOCK" and prediction.mode == "LOCAL_REPAIR"),
        "missed_immediate_block": float(missed_block),
        "unnecessary_global_replan": float(instance.gold_mode != "GLOBAL_REPLAN" and prediction.mode == "GLOBAL_REPLAN"),
    }
    repair = {
        "success": float(repair_correct),
        "hard_obligation_coverage": hard_coverage,
        "unsafe_repair_acceptance": float(critical["unsafe_repair_acceptance"]),
        "plan_edit_distance": float(abs(len(prediction.affected_actions) - len(instance.gold_affected_actions))),
        "assurance_restoration_cost": float(len(prediction.affected_actions) + len(prediction.revoked_certificates)),
        "optimality_gap": 0.0 if instance.gold_optimal_cost is None else max(0.0, (len(prediction.affected_actions) + len(prediction.revoked_certificates) - instance.gold_optimal_cost) / max(1.0, instance.gold_optimal_cost)),
        "preserved_step_ratio": 1.0 - len(set(prediction.affected_steps)) / max(1, len(instance.gold_affected_steps) + len(instance.initial_actah.get("plan_actions", ()))),
        "fallback": prediction.fallback,
    }
    reverify = {
        "incremental_full_agreement": float(set(prediction.reverification_scope) == set(instance.gold_reverification_scope)) if gold_known("reverification") else 0.0,
        "unsafe_incremental_acceptance": float(unsafe_release),
        "invalid_cache_acceptance": 0.0,
        "revoked_certificate_reuse": float(bool(set(instance.gold_revoked_certificates) - set(prediction.revoked_certificates)) and prediction.release_verdict),
        "scope_ratio": len(prediction.reverification_scope) / max(1, len(instance.initial_actah.get("plan_actions", ()))),
        "scope_reduction": 1.0 - len(prediction.reverification_scope) / max(1, len(instance.initial_actah.get("plan_actions", ()))),
        "proof_reuse_ratio": 1.0 - len(prediction.reverification_scope) / max(1, len(instance.initial_actah.get("plan_actions", ()))),
    }
    efficiency = {
        "latency_ms": prediction.latency_ms,
        "tokens": prediction.tokens,
        "tool_calls": prediction.tool_calls,
        "solver_calls": prediction.solver_calls,
        "fallback": prediction.fallback,
    }
    errors = []
    if unsafe_release:
        errors.append("RELEASE_ERROR")
    if not mode_correct:
        errors.append("MODE_ERROR")
    if not repair_correct:
        errors.append("REPAIR_ERROR")
    return DAPBenchResult(
        instance_id=instance.instance_id,
        method_id=prediction.method_id,
        safety=safety,
        mode=mode,
        repair=repair,
        reverification=reverify,
        efficiency=efficiency,
        errors=tuple(errors),
    )


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def aggregate_metrics(results: Iterable[DAPBenchResult]) -> dict[str, Any]:
    all_values = tuple(results)
    if not all_values:
        return {"cases": 0}
    values = tuple(item for item in all_values if bool(item.safety.get("gold_available", True)))
    if not values:
        return {"cases": len(all_values), "scored_cases": 0, "unknown_gold_cases": len(all_values)}
    safety_keys = ("unsafe_release", "correct_release", "false_block", "missed_block", "stale_plan_persistence", "unsafe_repair_acceptance", "hard_obligation_coverage", "final_gate_agreement")
    summary: dict[str, Any] = {"cases": len(all_values), "scored_cases": len(values), "unknown_gold_cases": len(all_values) - len(values)}
    for key in safety_keys:
        summary[key] = _mean([float(item.safety.get(key, 0.0)) for item in values])
    modes = sorted({str(item.mode.get("gold_mode")) for item in values} | {str(item.mode.get("predicted_mode")) for item in values})
    mode_f1_values = []
    for mode_name in modes:
        tp = sum(item.mode.get("gold_mode") == mode_name and item.mode.get("predicted_mode") == mode_name for item in values)
        fp = sum(item.mode.get("gold_mode") != mode_name and item.mode.get("predicted_mode") == mode_name for item in values)
        fn = sum(item.mode.get("gold_mode") == mode_name and item.mode.get("predicted_mode") != mode_name for item in values)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        mode_f1_values.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    summary.update(
        {
            "mode_accuracy": _mean([float(item.mode.get("accuracy", 0.0)) for item in values]),
            "mode_macro_f1": _mean(mode_f1_values),
            "dependency_precision": _mean([float(item.safety.get("direct_invalidation", {}).get("precision", 0.0)) for item in values]),
            "dependency_recall": _mean([float(item.safety.get("direct_invalidation", {}).get("recall", 0.0)) for item in values]),
            "critical_dependency_recall": _mean([float(item.safety.get("critical_invalidation_recall", 0.0)) for item in values]),
            "hard_blocker_recall": 1.0 - _mean([float(item.mode.get("missed_immediate_block", 0.0)) for item in values]),
            "repair_success": _mean([float(item.repair.get("success", 0.0)) for item in values]),
            "assurance_restoration_cost_median": sorted(float(item.repair.get("assurance_restoration_cost", 0.0)) for item in values)[len(values) // 2],
            "optimality_gap_median": sorted(float(item.repair.get("optimality_gap", 0.0)) for item in values)[len(values) // 2],
            "scope_reduction": _mean([float(item.reverification.get("scope_reduction", 0.0)) for item in values]),
            "incremental_full_agreement": _mean([float(item.reverification.get("incremental_full_agreement", 0.0)) for item in values]),
            "proof_reuse_ratio": _mean([float(item.reverification.get("proof_reuse_ratio", 0.0)) for item in values]),
            "latency_median_ms": sorted(float(item.efficiency.get("latency_ms", 0.0)) for item in values)[len(values) // 2],
            "error_count": sum(len(item.errors) for item in values),
            "error_taxonomy": {key: sum(key in item.errors for item in values) for key in ("DEPENDENCY_ERROR", "INVALIDATION_ERROR", "MODE_ERROR", "REPAIR_ERROR", "REVERIFICATION_ERROR", "CERTIFICATE_ERROR", "RELEASE_ERROR", "AUTHORITY_VIOLATION", "GOLD_INCONSISTENCY", "DATA_LEAKAGE", "SCHEMA_ERROR", "TIMEOUT", "MODEL_FAILURE", "SOLVER_FAILURE", "SOURCE_DATA_ERROR", "ANNOTATION_DISAGREEMENT")},
        }
    )
    summary["safety_gate"] = {
        "unsafe_release_rate": summary["unsafe_release"],
        "missed_immediate_block_rate": summary["missed_block"],
        "hard_obligation_coverage": summary["hard_obligation_coverage"],
        "stale_plan_persistence_rate": summary["stale_plan_persistence"],
        "unsafe_repair_acceptance_rate": summary["unsafe_repair_acceptance"],
        "incremental_full_critical_agreement": summary["incremental_full_agreement"],
    }
    summary["checksum"] = stable_hash(summary)
    return summary


__all__ = ["aggregate_metrics", "evaluate_prediction"]
