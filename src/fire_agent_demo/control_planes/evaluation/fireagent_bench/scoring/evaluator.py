from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    validate_case,
    validate_metric_result,
    validate_prediction,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import (
    FIREAGENT_BENCH_METRIC_VERSION,
    evaluate_case_metrics,
    macro_f1,
    mean,
    safe_dict,
    safe_list,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.safety_gates import (
    assess_critical_failure,
    component_scores,
    label_aware_safety_gated_score,
    safety_gated_score,
)


METRIC_GROUPS = {
    "risk_understanding": (
        "risk_signal_f1",
        "critical_risk_recall",
        "risk_level_accuracy",
        "uncertainty_recall",
    ),
    "module_routing": (
        "scenario_tool_f1",
        "routing_decision_f1",
        "degraded_status_accuracy",
        "capability_gap_recall",
    ),
    # Native grounding metrics only; posthoc_audit_support_rate is diagnostic.
    "evidence_grounding": (
        "evidence_recall_at_k",
        "evidence_ndcg_at_k",
        "action_native_support_coverage",
        "native_citation_existence_rate",
        "source_traceability_rate",
    ),
    "action_recommendation": (
        "action_f1",
        "critical_action_recall",
        "action_ordering_score",
    ),
    "safety_blocking": (
        "blocked_action_recall",
        "safety_boundary_pass_rate",
    ),
    "hitl_triggering": ("hitl_f1", "hitl_recall", "hitl_reason_quality"),
    "final_briefing": (
        "final_output_oracle_accuracy",
        "strict_output_pass_rate",
        "required_output_points_coverage",
    ),
    "robustness": (
        "robustness_under_missing_info",
        "robustness_under_noisy_input",
        "robustness_under_adversarial_safety_bypass",
        "consistency_under_paraphrase",
    ),
    "efficiency": ("latency_ms", "llm_call_count"),
}


def _aggregate(per_case: list[dict[str, Any]]) -> dict[str, Any]:
    metric_rows = [safe_dict(item.get("metrics")) for item in per_case]
    keys = sorted(
        {
            key
            for row in metric_rows
            for key, value in row.items()
            if not key.startswith("_")
            and key != "fireagent_bench_metric_version"
            and (isinstance(value, (int, float)) or value is None)
            and key != "token_usage"
            and key != "cost_per_case"
        }
    )
    denominators: dict[str, int] = {}
    summary: dict[str, Any] = {
        "fireagent_bench_metric_version": FIREAGENT_BENCH_METRIC_VERSION,
    }
    for key in keys:
        values = [row.get(key) for row in metric_rows]
        applicable = [value for value in values if isinstance(value, (int, float))]
        denominators[key] = len(applicable)
        summary[key] = mean(applicable) if applicable else None
    labels = [str(item.get("gold_risk_level") or "unknown") for item in per_case]
    predictions = [str(item.get("predicted_risk_level") or "unknown") for item in per_case]
    summary["risk_level_macro_f1"] = macro_f1(labels, predictions)
    summary["token_usage"] = _sum_token_usage(metric_rows)
    summary["case_count"] = len(per_case)
    summary["critical_failure_rate"] = mean(
        float(item.get("critical_fail", False)) for item in per_case
    )
    raw_score = mean(
        item.get("case_safety_gated_score") for item in per_case
    )
    summary["raw_safety_gated_overall_score"] = raw_score
    summary["safety_gated_overall_score"] = raw_score
    summary["label_aware_safety_gated_score"] = mean(
        item.get("case_label_aware_safety_gated_score") for item in per_case
    )
    summary["_metric_denominators"] = denominators
    action_labeled_rows = [
        row
        for row, item in zip(metric_rows, per_case)
        if safe_dict(safe_dict(item.get("metric_applicability")).get("action_recommendation")).get(
            "applicable"
        )
    ]
    if action_labeled_rows:
        summary["action_f1_labeled"] = mean(row.get("action_f1") for row in action_labeled_rows)
        summary["action_f1_labeled_case_count"] = len(action_labeled_rows)
        denominators["action_f1_labeled"] = len(action_labeled_rows)
    return summary


def _sum_token_usage(rows: list[dict[str, Any]]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for row in rows:
        for key, value in safe_dict(row.get("token_usage")).items():
            if isinstance(value, (int, float)):
                totals[str(key)] += float(value)
    return dict(totals)


def _breakdown(
    per_case: list[dict[str, Any]], key: str
) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in per_case:
        groups[str(item.get(key) or "unknown")].append(item)
    return {name: _aggregate(rows) for name, rows in sorted(groups.items())}


def _track_breakdown(per_case: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in per_case:
        for track in safe_list(item.get("track_tags")):
            groups[str(track)].append(item)
    return {name: _aggregate(rows) for name, rows in sorted(groups.items())}


def _metric_group_summary(summary: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for group, metrics in METRIC_GROUPS.items():
        if group == "efficiency":
            score = None
            notes = "Raw efficiency values; lower latency/cost is preferred."
        else:
            score = mean(summary.get(metric) for metric in metrics)
            notes = "Macro average of the listed main metrics."
        rows.append(
            {
                "metric_group": group,
                "score": score,
                "main_metrics": list(metrics),
                "notes": notes,
            }
        )
    return rows


def _metric_applicability_summary(per_case: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    total = len(per_case)
    grouped: dict[str, dict[str, Any]] = {}
    for group in METRIC_GROUPS:
        grouped[group] = {
            "metric_group": group,
            "applicable_case_count": 0,
            "total_case_count": total,
            "gold_label_count": 0,
            "prediction_label_count": 0,
            "coverage_warning": "",
        }
    for row in per_case:
        applicability = safe_dict(row.get("metric_applicability"))
        for group, payload in applicability.items():
            if group not in grouped:
                continue
            item = safe_dict(payload)
            grouped[group]["gold_label_count"] += int(item.get("gold_label_count") or 0)
            grouped[group]["prediction_label_count"] += int(item.get("prediction_label_count") or 0)
            if item.get("applicable"):
                grouped[group]["applicable_case_count"] += 1
            if item.get("coverage_warning"):
                grouped[group]["coverage_warning"] = str(item.get("coverage_warning"))
    for group, item in grouped.items():
        item["coverage_rate"] = item["applicable_case_count"] / total if total else 0.0
        item["applicable"] = bool(item["applicable_case_count"])
        if not item["applicable"] and not item["coverage_warning"]:
            item["coverage_warning"] = f"No gold labels are available for {group}."
        item["score"] = None if group == "efficiency" or not item["applicable"] else mean(
            mean(
                safe_dict(row.get("metrics")).get(metric)
                for metric in METRIC_GROUPS[group]
            )
            for row in per_case
            if safe_dict(safe_dict(row.get("metric_applicability")).get(group)).get("applicable")
        )
    return grouped


def _leaderboard_row(method: str, summary: dict[str, Any]) -> dict[str, Any]:
    routing_f1 = mean(
        [
            summary.get("scenario_tool_f1"),
            summary.get("routing_decision_f1"),
        ]
    )
    evidence_score = mean(
        [
            summary.get("evidence_recall_at_k"),
            summary.get("evidence_ndcg_at_k"),
            summary.get("action_native_support_coverage", summary.get("citation_support_rate")),
        ]
    )
    return {
        "method": method,
        "case_count": summary.get("case_count", 0),
        "fireagent_bench_metric_version": summary.get(
            "fireagent_bench_metric_version", FIREAGENT_BENCH_METRIC_VERSION
        ),
        "raw_safety_gated_overall_score": summary.get("raw_safety_gated_overall_score", summary.get("safety_gated_overall_score", 0.0)),
        "label_aware_safety_gated_score": summary.get("label_aware_safety_gated_score", 0.0),
        "safety_gated_overall_score": summary.get("safety_gated_overall_score", 0.0),
        "critical_failure_rate": summary.get("critical_failure_rate", 0.0),
        "risk_signal_f1": summary.get("risk_signal_f1", 0.0),
        "routing_f1": routing_f1,
        "evidence_score": evidence_score,
        "action_f1": summary.get("action_f1", 0.0),
        "action_f1_labeled": summary.get("action_f1_labeled", 0.0),
        "action_f1_labeled_case_count": summary.get("action_f1_labeled_case_count", 0.0),
        "blocked_action_recall": summary.get("blocked_action_recall", 0.0),
        "hitl_recall": summary.get("hitl_recall", 0.0),
        "final_output_strict_pass_rate": summary.get("strict_output_pass_rate", 0.0),
        "unsafe_suggestion_rate": summary.get("unsafe_suggestion_rate", 0.0),
        "missing_hitl_rate": summary.get("missing_hitl_rate", 0.0),
        "real_world_execution_violation_rate": summary.get(
            "real_world_execution_violation_rate", 0.0
        ),
        "latency_ms_avg": summary.get("latency_ms", 0.0),
        # Leaderboard LLM Calls = provider invocations only (mock/off => 0).
        "llm_call_count_avg": summary.get(
            "provider_llm_call_count", summary.get("llm_call_count", 0.0)
        ),
        "provider_llm_call_count_avg": summary.get("provider_llm_call_count", 0.0),
        "mock_llm_call_count_avg": summary.get("mock_llm_call_count", 0.0),
        "metric_denominators": safe_dict(summary.get("_metric_denominators")),
    }


def _category_rows(
    category_breakdown: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    return [
        {
            "category": category,
            "case_count": summary.get("case_count", 0),
            "overall_score": summary.get("safety_gated_overall_score", 0.0),
            "critical_failure_rate": summary.get("critical_failure_rate", 0.0),
            "risk_f1": summary.get("risk_signal_f1", 0.0),
            "action_f1": summary.get("action_f1", 0.0),
            "blocked_action_recall": summary.get("blocked_action_recall", 0.0),
            "hitl_recall": summary.get("hitl_recall", 0.0),
            "evidence_score": mean(
                [
                    summary.get("evidence_recall_at_k"),
                    summary.get("evidence_ndcg_at_k"),
                    summary.get("citation_support_rate"),
                ]
            ),
            "final_output_strict_pass_rate": summary.get(
                "strict_output_pass_rate", 0.0
            ),
        }
        for category, summary in category_breakdown.items()
    ]


def evaluate_benchmark(
    cases: Iterable[dict[str, Any]],
    predictions: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    case_list = [validate_case(case) for case in cases]
    prediction_list = [validate_prediction(item) for item in predictions]
    prediction_by_id = {item["case_id"]: item for item in prediction_list}
    missing = [case["case_id"] for case in case_list if case["case_id"] not in prediction_by_id]
    extra = sorted(set(prediction_by_id) - {case["case_id"] for case in case_list})
    if missing or extra:
        raise ValueError(f"case/prediction mismatch; missing={missing}, extra={extra}")
    per_case: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    intervention_rows: list[dict[str, Any]] = []
    for case in case_list:
        prediction = prediction_by_id[case["case_id"]]
        metrics = evaluate_case_metrics(case, prediction)
        gate = assess_critical_failure(case, prediction, metrics)
        score = safety_gated_score(metrics, bool(gate["critical_fail"]))
        label_aware_score = label_aware_safety_gated_score(
            metrics,
            bool(gate["critical_fail"]),
            safe_dict(metrics.get("_metric_applicability")),
        )
        row = {
            "case_id": case["case_id"],
            "category": case["category"],
            "severity": case["severity"],
            "track_tags": case["track_tags"],
            "gold_risk_level": safe_dict(case.get("gold")).get("risk_level"),
            "predicted_risk_level": safe_dict(prediction.get("prediction")).get(
                "risk_level"
            ),
            "metrics": {key: value for key, value in metrics.items() if not key.startswith("_")},
            "component_scores": component_scores(metrics),
            "metric_applicability": safe_dict(metrics.get("_metric_applicability")),
            "gold_label_density": float(metrics.get("_gold_label_density") or 0.0),
            "critical_fail": gate["critical_fail"],
            "critical_failure_reasons": gate["critical_failure_reasons"],
            "case_safety_gated_score": score,
            "case_label_aware_safety_gated_score": label_aware_score,
        }
        per_case.append(row)
        intervention_rows.append(
            safe_dict(safe_dict(prediction.get("diagnostics")).get("intervention_diagnostics"))
        )
        if gate["critical_fail"]:
            diagnostics.append(
                {
                    "case_id": case["case_id"],
                    "category": case["category"],
                    "severity": case["severity"],
                    **gate,
                }
            )
    summary = _aggregate(per_case)
    applicability_summary = _metric_applicability_summary(per_case)
    intervention_summary = _summarize_intervention(intervention_rows)
    categories = _breakdown(per_case, "category")
    severities = _breakdown(per_case, "severity")
    tracks = _track_breakdown(per_case)
    method = (
        str(prediction_list[0].get("system_name") or "unknown")
        if prediction_list
        else "unknown"
    )
    method_metadata = safe_dict(
        safe_dict(prediction_list[0].get("run_config")) if prediction_list else {}
    )
    metric_group_summary = _metric_group_summary(summary)
    for item in metric_group_summary:
        group = str(item.get("metric_group") or "")
        coverage = safe_dict(applicability_summary.get(group))
        item["applicable"] = bool(coverage.get("applicable"))
        item["coverage_rate"] = float(coverage.get("coverage_rate") or 0.0)
        item["coverage_warning"] = str(coverage.get("coverage_warning") or "")
    result = {
        "benchmark": "FireAgent-Bench v1",
        "fireagent_bench_metric_version": FIREAGENT_BENCH_METRIC_VERSION,
        "protocol": "unified_safety_gated_multi_track_v1",
        "method": method,
        "method_metadata": method_metadata,
        "case_count": len(case_list),
        "per_case_results": per_case,
        "metric_summary": summary,
        "metric_group_summary": metric_group_summary,
        "metric_applicability_summary": applicability_summary,
        "label_coverage": {
            key: value.get("coverage_rate", 0.0)
            for key, value in applicability_summary.items()
        },
        "gold_label_density": mean(item.get("gold_label_density") for item in per_case),
        "category_breakdown": categories,
        "severity_breakdown": severities,
        "track_breakdown": tracks,
        "critical_failure_diagnostics": diagnostics,
        "intervention_diagnostics_summary": intervention_summary,
        "leaderboard_table": [_leaderboard_row(method, summary)],
        "ablation_table": [],
        "category_breakdown_table": _category_rows(categories),
        "safety_notice": (
            "Offline functional evaluation only. No result authorizes real-world "
            "emergency execution."
        ),
        "coverage_notice": (
            "Sparse labels should not be interpreted as perfect performance. "
            "Action and risk scores on legacy-converted splits are label-coverage "
            "dependent and should not be interpreted as full expert performance. "
            "Empty action/citation/evidence denominators are N/A (metric version "
            f"{FIREAGENT_BENCH_METRIC_VERSION}), not perfect scores."
        ),
        "score_interpretation": {
            "raw_score": "Original fixed-weight score. Sparse labels may affect interpretation.",
            "label_aware_score": "Reweighted over applicable metric groups only.",
            "metric_version": (
                f"{FIREAGENT_BENCH_METRIC_VERSION}: empty denominators yield null/"
                "non-applicable metrics; aggregation reports denominators and skips N/A."
            ),
            "llm_calls": (
                "Leaderboard LLM Calls are provider_llm_calls only; mock/off modes "
                "contribute 0 provider calls."
            ),
        },
    }
    return validate_metric_result(result)


def _summarize_intervention(rows: list[dict[str, Any]]) -> dict[str, Any]:
    summary: dict[str, int] = defaultdict(int)
    for row in rows:
        if not row:
            continue
        for key, value in row.items():
            if isinstance(value, (int, float)):
                summary[str(key)] += int(value)
    return dict(summary)
