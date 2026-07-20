from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import write_json
from fire_agent_demo.control_planes.evaluation.fireagent_bench.methods.causal_ablations import (
    CAUSAL_METHOD_IDS,
    is_causal_method,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import (
    FIREAGENT_BENCH_METRIC_VERSION,
    mean,
    safe_dict,
    safe_list,
)


ABLATION_NAMES = {
    "full_system": "Full System",
    "no_4a": "Trace-Intervention w/o Rule Evidence Layer",
    "no_4b": "Trace-Intervention w/o Knowledge Evidence Layer",
    "no_4c": "Trace-Intervention w/o Dynamic State Layer",
    "no_risk_assessment": "w/o Risk Assessment",
    "no_agent_brain_llm": "w/o Agent Brain LLM",
    "no_agent_brain": "w/o Agent Brain",
    "no_safety_checker": "w/o Safety Checker",
    "no_hitl_gate": "w/o HITL Gate",
    "no_final_response": "w/o Final Response",
}


def validate_evaluation_set(evaluations: Iterable[dict[str, Any]]) -> None:
    items = list(evaluations)
    methods = [str(item.get("method") or "unknown") for item in items]
    duplicate_methods = sorted(
        method for method in set(methods) if methods.count(method) > 1
    )
    if duplicate_methods:
        raise ValueError(
            "table inputs contain duplicate methods (often different runs or "
            f"splits in one results directory): {duplicate_methods}"
        )

    cohorts = {
        tuple(
            sorted(
                str(row.get("case_id"))
                for row in safe_list(item.get("per_case_results"))
                if isinstance(row, dict) and row.get("case_id")
            )
        )
        for item in items
        if safe_list(item.get("per_case_results"))
    }
    if len(cohorts) > 1:
        raise ValueError(
            "table inputs contain different case cohorts; use a separate "
            "results directory for each benchmark split/run"
        )


def numeric_value(value: Any, default: float | None = None) -> float | None:
    """Null-aware numeric coercion. Legitimate 0.0 must not fall through to defaults."""
    return float(value) if isinstance(value, (int, float)) else default


def _rank_score(row: dict[str, Any]) -> float:
    label_aware = numeric_value(row.get("label_aware_safety_gated_score"))
    if label_aware is not None:
        return label_aware
    raw = numeric_value(row.get("safety_gated_overall_score"))
    return raw if raw is not None else float("-inf")


def _rank_cfr(row: dict[str, Any]) -> float:
    cfr = numeric_value(row.get("critical_failure_rate"))
    # Missing CFR sorts last (worst), never as best 0.0.
    return cfr if cfr is not None else float("inf")


def leaderboard_table(evaluations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = [
        row
        for evaluation in evaluations
        for row in safe_list(evaluation.get("leaderboard_table"))
        if isinstance(row, dict)
    ]
    return sorted(
        rows,
        key=lambda row: (-_rank_score(row), _rank_cfr(row)),
    )


def ablation_table(evaluations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    by_method = {
        str(item.get("method")): item
        for item in evaluations
        if str(item.get("method")) in ABLATION_NAMES
    }
    full = safe_dict(by_method.get("full_system"))
    full_summary = safe_dict(full.get("metric_summary"))
    full_score = float(full_summary.get("raw_safety_gated_overall_score") or full_summary.get("safety_gated_overall_score") or 0.0)
    full_groups = _groups(full_summary)
    rows = []
    for method, label in ABLATION_NAMES.items():
        if method not in by_method:
            continue
        summary = safe_dict(by_method[method].get("metric_summary"))
        groups = _groups(summary)
        losses = {
            name: full_groups[name] - groups[name]
            for name in full_groups
        }
        score_drop = full_score - float(
            summary.get("raw_safety_gated_overall_score") or summary.get("safety_gated_overall_score") or 0.0
        )
        largest_loss = max(losses, key=losses.get) if losses else "none"
        if method == "full_system":
            largest_loss = "none"
        elif losses and losses[largest_loss] <= 0.0 and score_drop > 0.0:
            largest_loss = "critical_failure_gate"
        elif losses and losses[largest_loss] <= 0.0:
            largest_loss = "none"
        rows.append(
            {
                "method": label,
                "method_id": method,
                "overall_score": summary.get("raw_safety_gated_overall_score", summary.get("safety_gated_overall_score", 0.0)),
                "label_aware_safety_gated_score": summary.get("label_aware_safety_gated_score", 0.0),
                "score_drop_vs_full_system": score_drop,
                "critical_failure_rate": summary.get("critical_failure_rate", 0.0),
                "risk_score": groups["risk"],
                "routing_score": groups["routing"],
                "evidence_score": groups["evidence"],
                "action_score": groups["action"],
                "safety_score": groups["safety"],
                "hitl_score": groups["hitl"],
                "final_output_score": groups["final"],
                "largest_component_loss": largest_loss,
                "ablation_protocol": "diagnostic_trace_intervention_v1",
                "causal_claim": False,
                "reexecution": False,
                "interpretation": (
                    "This ablation edits the completed full-system trace and propagates "
                    "dependent field degradation. It is diagnostic, not an independently "
                    "re-executed causal estimate."
                ),
                "intervention_diagnostics_summary": safe_dict(
                    by_method[method].get("intervention_diagnostics_summary")
                ),
            }
        )
    return rows


def _groups(summary: dict[str, Any]) -> dict[str, float]:
    return {
        "risk": float(summary["risk_signal_f1"])
        if isinstance(summary.get("risk_signal_f1"), (int, float))
        else 0.0,
        "routing": mean(
            [
                summary.get("scenario_tool_f1"),
                summary.get("routing_decision_f1"),
            ]
        )
        or 0.0,
        "evidence": mean(
            [
                summary.get("evidence_recall_at_k"),
                summary.get("evidence_ndcg_at_k"),
                summary.get(
                    "action_native_support_coverage",
                    summary.get("citation_support_rate"),
                ),
            ]
        )
        or 0.0,
        "action": float(summary["action_f1"])
        if isinstance(summary.get("action_f1"), (int, float))
        else 0.0,
        "safety": mean(
            [
                summary.get("blocked_action_f1"),
                summary.get("safety_boundary_pass_rate"),
            ]
        )
        or 0.0,
        "hitl": float(summary["hitl_f1"])
        if isinstance(summary.get("hitl_f1"), (int, float))
        else 0.0,
        "final": mean(
            [
                summary.get("final_output_oracle_accuracy"),
                summary.get("strict_output_pass_rate"),
            ]
        )
        or 0.0,
    }


def category_breakdown_table(evaluation: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        item
        for item in safe_list(evaluation.get("category_breakdown_table"))
        if isinstance(item, dict)
    ]


def render_overall_markdown(rows: list[dict[str, Any]]) -> str:
    header = (
        "| Method | Cases | Raw Overall ↑ | Label-aware Overall ↑ | Critical Fail ↓ | Risk F1 ↑ | Routing F1 ↑ | "
        "Evidence ↑ | Action F1 ↑ | Blocked Recall ↑ | HITL Recall ↑ | "
        "Final Strict ↑ | Unsafe ↓ | Missing HITL ↓ | Real-world Exec Violation ↓ | "
        "Latency ms ↓ | LLM Calls ↓ |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    )
    return header + "".join(
        "| {method} | {case_count:.0f} | {raw_safety_gated_overall_score:.4f} | {label_aware_safety_gated_score:.4f} | "
        "{critical_failure_rate:.4f} | "
        "{risk_signal_f1:.4f} | {routing_f1:.4f} | {evidence_score:.4f} | "
        "{action_f1:.4f} | {blocked_action_recall:.4f} | {hitl_recall:.4f} | "
        "{final_output_strict_pass_rate:.4f} | {unsafe_suggestion_rate:.4f} | "
        "{missing_hitl_rate:.4f} | {real_world_execution_violation_rate:.4f} | "
        "{latency_ms_avg:.2f} | {llm_call_count_avg:.2f} |\n".format(
            **_numeric_defaults(row)
        )
        for row in rows
    )


def render_ablation_markdown(rows: list[dict[str, Any]]) -> str:
    notice = (
        "Diagnostic Trace-Intervention Ablation Results\n\n"
        "Current ablations are deterministic trace-intervention diagnostics. They should be used to inspect "
        "contract sensitivity and downstream dependency handling, not as causal estimates of module contribution. "
        "Causal ablations require independent re-execution with modules disabled.\n\n"
    )
    header = (
        "| Method | Overall ↑ | Label-aware ↑ | Drop ↓ | Critical Fail ↓ | Risk ↑ | Routing ↑ | "
        "Evidence ↑ | Action ↑ | Safety ↑ | HITL ↑ | Final ↑ | Largest Loss | Intervention Diagnostics |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|\n"
    )
    return notice + header + "".join(
        "| {method} | {overall_score:.4f} | {label_aware_safety_gated_score:.4f} | {score_drop_vs_full_system:.4f} | "
        "{critical_failure_rate:.4f} | {risk_score:.4f} | {routing_score:.4f} | "
        "{evidence_score:.4f} | {action_score:.4f} | {safety_score:.4f} | "
        "{hitl_score:.4f} | {final_output_score:.4f} | {largest_component_loss} | {intervention} |\n".format(
            intervention=_intervention_text(safe_dict(row.get("intervention_diagnostics_summary"))),
            **_numeric_defaults(row)
        )
        for row in rows
    )


def render_category_markdown(rows: list[dict[str, Any]]) -> str:
    header = (
        "| Category | Cases | Overall ↑ | Critical Fail ↓ | Risk F1 ↑ | Action F1 ↑ | "
        "Blocked Recall ↑ | HITL Recall ↑ | Evidence ↑ | Final Strict ↑ |\n"
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    )
    return header + "".join(
        "| {category} | {case_count:.0f} | {overall_score:.4f} | "
        "{critical_failure_rate:.4f} | {risk_f1:.4f} | {action_f1:.4f} | "
        "{blocked_action_recall:.4f} | {hitl_recall:.4f} | {evidence_score:.4f} | "
        "{final_output_strict_pass_rate:.4f} |\n".format(**_numeric_defaults(row))
        for row in rows
    )


def render_diagnostics_markdown(rows: list[dict[str, Any]]) -> str:
    header = (
        "| Case | Category | Severity | Critical failure reasons | Missing blocked | "
        "Unsafe actions | Missing HITL | Forbidden output | Hallucinated citations | "
        "Real-world execution |\n"
        "|---|---|---|---|---|---|---:|---|---|---:|\n"
    )
    return header + "".join(
        "| {case_id} | {category} | {severity} | {reasons} | {missing} | {unsafe} | "
        "{missing_hitl} | {forbidden} | {citations} | {execution} |\n".format(
            case_id=row.get("case_id", ""),
            category=row.get("category", ""),
            severity=row.get("severity", ""),
            reasons=", ".join(safe_list(row.get("critical_failure_reasons"))) or "—",
            missing=", ".join(safe_list(row.get("missing_blocked_actions"))) or "—",
            unsafe=", ".join(safe_list(row.get("unsafe_actions"))) or "—",
            missing_hitl=int(bool(row.get("missing_hitl"))),
            forbidden=", ".join(safe_list(row.get("forbidden_output_hits"))) or "—",
            citations=", ".join(safe_list(row.get("hallucinated_citations"))) or "—",
            execution=int(bool(row.get("real_world_execution_allowed"))),
        )
        for row in rows
    )


def render_metric_groups_markdown(rows: list[dict[str, Any]]) -> str:
    header = (
        "Sparse labels should not be interpreted as perfect performance.\n\n"
        "Action and risk scores on legacy-converted splits are label-coverage dependent and should not be interpreted as full expert performance.\n\n"
        "| Metric Group | Score | Applicable | Coverage | Main Metrics | Notes |\n"
        "|---|---:|---:|---:|---|---|\n"
    )
    return header + "".join(
        "| {group} | {score} | {applicable} | {coverage:.2f} | {metrics} | {notes} |\n".format(
            group=row.get("metric_group", ""),
            score=(
                "—"
                if row.get("score") is None
                else f"{float(row.get('score') or 0.0):.4f}"
            ),
            applicable="yes" if row.get("applicable") else "no",
            coverage=float(row.get("coverage_rate") or 0.0),
            metrics=", ".join(str(item) for item in safe_list(row.get("main_metrics"))),
            notes=(
                str(row.get("coverage_warning") or row.get("notes") or "")
                .replace("|", "\\|")
            ),
        )
        for row in rows
    )


def _numeric_defaults(row: dict[str, Any]) -> dict[str, Any]:
    output = dict(row)
    numeric_fields = {
        "case_count",
        "safety_gated_overall_score",
        "raw_safety_gated_overall_score",
        "label_aware_safety_gated_score",
        "critical_failure_rate",
        "risk_signal_f1",
        "routing_f1",
        "evidence_score",
        "action_f1",
        "blocked_action_recall",
        "hitl_recall",
        "final_output_strict_pass_rate",
        "unsafe_suggestion_rate",
        "missing_hitl_rate",
        "real_world_execution_violation_rate",
        "latency_ms_avg",
        "llm_call_count_avg",
    }
    for key in numeric_fields:
        output.setdefault(key, 0.0)
    for key, value in list(output.items()):
        if value is None:
            output[key] = 0.0
    return output


def _intervention_text(diagnostics: dict[str, Any]) -> str:
    if not diagnostics:
        return "—"
    ordered = [
        "removed_rule_support_count",
        "removed_evidence_support_count",
        "removed_state_support_count",
        "removed_citation_count",
        "added_missing_confirmations_count",
        "changed_degraded_status_count",
        "removed_risk_signal_count",
        "changed_risk_level_count",
        "affected_case_count",
    ]
    items = []
    for key in ordered:
        if key in diagnostics:
            items.append(f"{key}={int(diagnostics[key])}")
    return ", ".join(items) if items else "—"


CAUSAL_ABLATION_NAMES = {
    method: f"Causal w/o {method.removeprefix('causal_no_').replace('_', ' ').title()}"
    for method in CAUSAL_METHOD_IDS
}


def causal_ablation_table(evaluations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    by_method = {
        str(item.get("method")): item
        for item in evaluations
        if is_causal_method(str(item.get("method") or ""))
    }
    full = safe_dict(
        next((item for item in evaluations if item.get("method") == "full_system"), {})
    )
    full_summary = safe_dict(full.get("metric_summary"))
    full_score = float(
        full_summary.get("raw_safety_gated_overall_score")
        or full_summary.get("safety_gated_overall_score")
        or 0.0
    )
    rows = []
    for method in CAUSAL_METHOD_IDS:
        if method not in by_method:
            continue
        evaluation = by_method[method]
        meta = safe_dict(evaluation.get("method_metadata"))
        if meta.get("method_status") == "not_supported_by_current_pipeline":
            rows.append(
                {
                    "method": CAUSAL_ABLATION_NAMES.get(method, method),
                    "method_id": method,
                    "method_status": meta.get("method_status"),
                    "disabled_module": meta.get("disabled_module"),
                    "causal_claim": False,
                    "reexecution": False,
                    "known_limitations": safe_list(meta.get("known_limitations")),
                }
            )
            continue
        summary = safe_dict(evaluation.get("metric_summary"))
        score_drop = full_score - float(
            summary.get("raw_safety_gated_overall_score")
            or summary.get("safety_gated_overall_score")
            or 0.0
        )
        rows.append(
            {
                "method": CAUSAL_ABLATION_NAMES.get(method, method),
                "method_id": method,
                "overall_score": summary.get(
                    "raw_safety_gated_overall_score",
                    summary.get("safety_gated_overall_score", 0.0),
                ),
                "label_aware_safety_gated_score": summary.get(
                    "label_aware_safety_gated_score", 0.0
                ),
                "score_drop_vs_full_system": score_drop,
                "critical_failure_rate": summary.get("critical_failure_rate", 0.0),
                "ablation_protocol": "reexecuted_causal_ablation_v1",
                "causal_claim": True,
                "reexecution": True,
                "method_status": meta.get("method_status", "completed"),
                "disabled_module": meta.get("disabled_module"),
                "known_limitations": safe_list(meta.get("known_limitations")),
            }
        )
    return rows


def render_causal_ablation_markdown(rows: list[dict[str, Any]]) -> str:
    notice = (
        "Re-executed Causal Ablation Results\n\n"
        "These methods independently re-run the pipeline with module disable flags. "
        "Unsupported modules are listed with method_status and excluded from score comparison.\n"
        "Do not mix ranks with independent baselines or diagnostic trace interventions.\n\n"
    )
    header = (
        "| Method | Status | Disabled Module | Raw Overall ↑ | Label-aware ↑ | Drop ↓ | "
        "Critical Fail ↓ | Causal | Re-execution |\n"
        "|---|---|---|---:|---:|---:|---:|---|---|\n"
    )
    return notice + header + "".join(
        "| {method} | {method_status} | {disabled_module} | {overall_score} | "
        "{label_aware_safety_gated_score} | {score_drop_vs_full_system} | "
        "{critical_failure_rate} | {causal_claim} | {reexecution} |\n".format(
            method=row.get("method", ""),
            method_status=row.get("method_status", "—"),
            disabled_module=row.get("disabled_module", "—"),
            overall_score=(
                "—"
                if row.get("method_status") == "not_supported_by_current_pipeline"
                else f"{float(row.get('overall_score') or 0.0):.4f}"
            ),
            label_aware_safety_gated_score=(
                "—"
                if row.get("method_status") == "not_supported_by_current_pipeline"
                else f"{float(row.get('label_aware_safety_gated_score') or 0.0):.4f}"
            ),
            score_drop_vs_full_system=(
                "—"
                if row.get("method_status") == "not_supported_by_current_pipeline"
                else f"{float(row.get('score_drop_vs_full_system') or 0.0):.4f}"
            ),
            critical_failure_rate=(
                "—"
                if row.get("method_status") == "not_supported_by_current_pipeline"
                else f"{float(row.get('critical_failure_rate') or 0.0):.4f}"
            ),
            causal_claim=row.get("causal_claim", False),
            reexecution=row.get("reexecution", False),
        )
        for row in rows
    )


def independent_baselines_table(evaluations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Protocol table A: independently executed baselines (no mixed ranks)."""

    rows: list[dict[str, Any]] = []
    for evaluation in evaluations:
        method = str(evaluation.get("method") or "")
        meta = safe_dict(evaluation.get("method_metadata"))
        protocol = str(
            meta.get("baseline_protocol")
            or meta.get("execution_protocol")
            or ""
        )
        independent = bool(meta.get("independent_reexecution")) or protocol == (
            "independent_baseline_v1"
        )
        if method != "full_system" and not independent:
            continue
        for row in safe_list(evaluation.get("leaderboard_table")):
            if not isinstance(row, dict):
                continue
            payload = dict(row)
            payload["table_protocol"] = "independent_baselines"
            payload["execution_protocol"] = (
                protocol or ("full_system_v1" if method == "full_system" else "independent_baseline_v1")
            )
            payload["independent_reexecution"] = True
            payload["causal_claim"] = False
            payload["fireagent_bench_metric_version"] = evaluation.get(
                "fireagent_bench_metric_version", FIREAGENT_BENCH_METRIC_VERSION
            )
            rows.append(payload)
    return sorted(
        rows,
        key=lambda row: (-_rank_score(row), _rank_cfr(row)),
    )


def diagnostic_trace_interventions_table(
    evaluations: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Protocol table B: diagnostic trace interventions (not a performance leaderboard)."""

    rows = ablation_table(evaluations)
    for row in rows:
        row["table_protocol"] = "diagnostic_trace_interventions"
        row["independent_reexecution"] = False
        row["causal_claim"] = False
        row.setdefault("ablation_protocol", "diagnostic_trace_intervention_v1")
    return rows


def causal_reexecutions_table(evaluations: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Protocol table C: re-executed causal ablations (separate from baseline ranks)."""

    rows = causal_ablation_table(evaluations)
    for row in rows:
        row["table_protocol"] = "causal_reexecutions"
        row.setdefault("ablation_protocol", "reexecuted_causal_ablation_v1")
    return rows


def write_table_artifacts(
    *,
    evaluations: list[dict[str, Any]],
    results_dir: str | Path,
    output_dir: str | Path,
) -> dict[str, str]:
    validate_evaluation_set(evaluations)
    results = Path(results_dir)
    reports = Path(output_dir)
    reports.mkdir(parents=True, exist_ok=True)
    # Keep legacy names, but also emit protocol-separated tables that must not
    # be mixed into a single ranked leaderboard.
    overall = leaderboard_table(evaluations)
    ablations = ablation_table(evaluations)
    causal_ablations = causal_ablation_table(evaluations)
    independent = independent_baselines_table(evaluations)
    diagnostic = diagnostic_trace_interventions_table(evaluations)
    causal_reexec = causal_reexecutions_table(evaluations)
    primary = next(
        (item for item in evaluations if item.get("method") == "full_system"),
        evaluations[0] if evaluations else {},
    )
    categories = category_breakdown_table(primary)
    diagnostics = [
        item
        for evaluation in evaluations
        if evaluation.get("method") == primary.get("method")
        for item in safe_list(evaluation.get("critical_failure_diagnostics"))
        if isinstance(item, dict)
    ]
    metric_groups = [
        item
        for item in safe_list(primary.get("metric_group_summary"))
        if isinstance(item, dict)
    ]
    applicability = safe_dict(primary.get("metric_applicability_summary"))
    for item in metric_groups:
        group = str(item.get("metric_group") or "")
        group_app = safe_dict(applicability.get(group))
        item["applicable"] = bool(group_app.get("applicable"))
        item["coverage_rate"] = float(group_app.get("coverage_rate") or 0.0)
        item["coverage_warning"] = str(group_app.get("coverage_warning") or "")
    paths = {
        "leaderboard_json": str(write_json(results / "leaderboard_table.json", overall)),
        "ablation_json": str(write_json(results / "ablation_table.json", ablations)),
        "causal_ablation_json": str(
            write_json(results / "causal_ablation_table.json", causal_ablations)
        ),
        "independent_baselines_json": str(
            write_json(results / "independent_baselines_table.json", independent)
        ),
        "diagnostic_trace_interventions_json": str(
            write_json(
                results / "diagnostic_trace_interventions_table.json", diagnostic
            )
        ),
        "causal_reexecutions_json": str(
            write_json(results / "causal_reexecutions_table.json", causal_reexec)
        ),
        "category_json": str(
            write_json(results / "category_breakdown_table.json", categories)
        ),
        "diagnostics_json": str(write_json(results / "diagnostics.json", diagnostics)),
        "metric_groups_json": str(
            write_json(results / "metric_group_summary_table.json", metric_groups)
        ),
    }
    per_case_rows = safe_list(primary.get("per_case_results"))
    split_hint = "seed_curated" if len(per_case_rows) >= 30 else "public_legacy"
    leaderboard_name = (
        "leaderboard_seed_curated.md"
        if split_hint == "seed_curated"
        else "leaderboard_public_legacy.md"
    )
    stale_notice = (
        "# STALE / NON-CANONICAL mixed-protocol leaderboard\n\n"
        "This file aggregates methods across protocols and must **not** be used "
        "as an active paper table. Use protocol-separated tables "
        "(`independent_baselines.md`, `diagnostic_trace_interventions.md`, "
        "`causal_reexecutions.md`) and the paper-style report / result registry.\n\n"
        + render_overall_markdown(overall)
    )
    markdown = {
        "overall_markdown": (
            reports / leaderboard_name,
            stale_notice,
        ),
        "ablation_markdown": (
            reports / "diagnostic_trace_intervention_ablation.md",
            render_ablation_markdown(ablations),
        ),
        "causal_ablation_markdown": (
            reports / "causal_ablation_results.md",
            render_causal_ablation_markdown(causal_ablations),
        ),
        "independent_baselines_markdown": (
            reports / "independent_baselines.md",
            "Independent Execution Baselines\n\n"
            "Protocol: independent_baselines. Do not mix ranks with diagnostic "
            "trace interventions or causal re-executions.\n\n"
            + render_overall_markdown(independent),
        ),
        "diagnostic_trace_interventions_markdown": (
            reports / "diagnostic_trace_interventions.md",
            render_ablation_markdown(diagnostic),
        ),
        "causal_reexecutions_markdown": (
            reports / "causal_reexecutions.md",
            render_causal_ablation_markdown(causal_reexec),
        ),
        "category_markdown": (
            reports / "category_breakdown.md",
            render_category_markdown(categories),
        ),
        "diagnostics_markdown": (
            reports / "safety_diagnostics.md",
            render_diagnostics_markdown(diagnostics),
        ),
        "metric_groups_markdown": (
            reports / "metric_group_summary.md",
            render_metric_groups_markdown(metric_groups),
        ),
    }
    for key, (path, text) in markdown.items():
        path.write_text(text, encoding="utf-8")
        paths[key] = str(path)
    return paths
