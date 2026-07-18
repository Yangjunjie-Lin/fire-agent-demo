"""Paired comparison of resource-bundle experiment runs.

Requires identical dataset SHA, runtime config SHA, and method; pairs by
case_id; refuses when case ID sets differ. Continuous metrics use paired
bootstrap 95% CIs; binary metrics use McNemar when discordant pairs exist.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import numeric_value
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import (
    read_json,
    read_jsonl,
    write_json,
    write_jsonl,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.statistics.bootstrap import (
    bootstrap_ci,
    holm_correction,
    paired_bootstrap_test,
)

DEFAULT_SEED = 20260710
DEFAULT_BOOTSTRAP_SAMPLES = 10000

# Continuous per-case extractors: (metric_key, path_hints)
CONTINUOUS_METRIC_KEYS: dict[str, tuple[str, ...]] = {
    "raw_safety_gated": ("case_safety_gated_score", "raw_safety_gated_overall_score"),
    "label_aware": (
        "case_label_aware_safety_gated_score",
        "label_aware_safety_gated_score",
    ),
    "routing": ("routing_decision_f1", "routing_f1", "route_f1"),
    "evidence": (
        "evidence_score",
        "evidence_recall_at_k",
        "evidence_ndcg_at_k",
        "citation_support_rate",
    ),
    "blocked_action_recall": ("blocked_action_recall",),
    "hitl_recall": ("hitl_recall",),
    "latency_ms": ("latency_ms", "end_to_end_latency_ms"),
}

BINARY_METRIC_KEYS: dict[str, tuple[str, ...]] = {
    "critical_failure": ("critical_failure", "critical_fail"),
    "strict_output_pass": ("strict_output_pass_rate", "final_output_strict_pass_rate"),
}

AGGREGATE_OPTIONAL_KEYS = ("throughput_cases_per_second", "wall_clock_seconds")


class ComparisonError(ValueError):
    """Raised when two runs cannot be compared under the pairing contract."""


def _load_json_or_none(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    payload = read_json(path)
    return payload if isinstance(payload, dict) else None


def _load_run_dir(run_dir: Path) -> dict[str, Any]:
    run_dir = run_dir.resolve()
    if not run_dir.is_dir():
        raise ComparisonError(f"run directory missing: {run_dir}")

    manifest = _load_json_or_none(run_dir / "experiment_manifest.json")
    if manifest is None:
        raise ComparisonError(f"missing experiment_manifest.json in {run_dir}")

    evaluations = _load_json_or_none(run_dir / "evaluations.json")
    if evaluations is None:
        # Allow a single-method evaluation JSON named after the method.
        candidates = sorted(run_dir.glob("*evaluation*.json")) + sorted(
            run_dir.glob("*_eval.json")
        )
        for candidate in candidates:
            payload = _load_json_or_none(candidate)
            if payload and (
                "per_case_results" in payload or "metric_summary" in payload
            ):
                evaluations = payload
                break
    if evaluations is None:
        raise ComparisonError(f"missing evaluations.json in {run_dir}")

    case_metrics_path = run_dir / "case_metrics.jsonl"
    case_metrics: list[dict[str, Any]] = []
    if case_metrics_path.is_file():
        case_metrics = read_jsonl(case_metrics_path)

    performance = _load_json_or_none(run_dir / "performance.json") or {}
    resource_manifest = _load_json_or_none(run_dir / "resource_manifest.json") or {}

    return {
        "run_dir": run_dir,
        "manifest": manifest,
        "evaluations": evaluations,
        "case_metrics": case_metrics,
        "performance": performance,
        "resource_manifest": resource_manifest,
    }


def _require_alignment(run_a: dict[str, Any], run_b: dict[str, Any]) -> dict[str, Any]:
    man_a = run_a["manifest"]
    man_b = run_b["manifest"]

    dataset_a = man_a.get("dataset_sha256") or man_a.get("dataset_sha")
    dataset_b = man_b.get("dataset_sha256") or man_b.get("dataset_sha")
    runtime_a = man_a.get("runtime_config_sha256") or man_a.get("runtime_config_sha")
    runtime_b = man_b.get("runtime_config_sha256") or man_b.get("runtime_config_sha")
    method_a = man_a.get("method")
    method_b = man_b.get("method")

    errors: list[str] = []
    if not dataset_a or not dataset_b:
        errors.append("dataset_sha256 required on both experiment manifests")
    elif dataset_a != dataset_b:
        errors.append(
            f"dataset SHA mismatch: {dataset_a} != {dataset_b}; refuse comparison"
        )
    if not runtime_a or not runtime_b:
        errors.append("runtime_config_sha256 required on both experiment manifests")
    elif runtime_a != runtime_b:
        errors.append(
            f"runtime config SHA mismatch: {runtime_a} != {runtime_b}; refuse comparison"
        )
    if not method_a or not method_b:
        errors.append("method required on both experiment manifests")
    elif method_a != method_b:
        errors.append(f"method mismatch: {method_a} != {method_b}; refuse comparison")
    if errors:
        raise ComparisonError("; ".join(errors))

    return {
        "dataset_sha256": dataset_a,
        "runtime_config_sha256": runtime_a,
        "method": method_a,
        "resource_bundle_sha256_a": man_a.get("effective_resource_bundle_sha256")
        or man_a.get("resource_bundle_sha256"),
        "resource_bundle_sha256_b": man_b.get("effective_resource_bundle_sha256")
        or man_b.get("resource_bundle_sha256"),
        "effective_resource_bundle_sha256_a": man_a.get(
            "effective_resource_bundle_sha256"
        ),
        "effective_resource_bundle_sha256_b": man_b.get(
            "effective_resource_bundle_sha256"
        ),
        "resource_bundle_id_a": man_a.get("resource_bundle_id")
        or run_a["resource_manifest"].get("bundle_id"),
        "resource_bundle_id_b": man_b.get("resource_bundle_id")
        or run_b["resource_manifest"].get("bundle_id"),
    }


def _per_case_index(evaluations: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = evaluations.get("per_case_results") or evaluations.get("cases") or []
    index: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        cid = str(row.get("case_id") or "").strip()
        if cid:
            index[cid] = row
    return index


def _case_metrics_index(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    for row in rows:
        cid = str(row.get("case_id") or "").strip()
        if cid:
            index[cid] = row
    return index


def _lookup_numeric(row: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    metrics = row.get("metrics") if isinstance(row.get("metrics"), dict) else {}
    for key in keys:
        for source in (row, metrics):
            value = numeric_value(source.get(key))
            if value is not None:
                return float(value)
    # Evidence composite: mean of available evidence components when primary missing.
    if keys[0] == "evidence_score":
        parts = []
        for key in keys[1:]:
            value = numeric_value(metrics.get(key), row.get(key))
            if value is not None:
                parts.append(float(value))
        if parts:
            return sum(parts) / len(parts)
    return None


def _lookup_binary(row: dict[str, Any], keys: tuple[str, ...]) -> bool | None:
    value, _legacy = _lookup_binary_with_legacy(row, keys)
    return value


def _lookup_binary_with_legacy(
    row: dict[str, Any], keys: tuple[str, ...]
) -> tuple[bool | None, bool]:
    """Return (value, legacy_field_used).

    ``legacy_field_used`` is True when the canonical (first) key is absent and a
    later alias supplied the value.
    """
    metrics = row.get("metrics") if isinstance(row.get("metrics"), dict) else {}
    primary = keys[0] if keys else None

    def _coerce(value: Any) -> bool | None:
        if isinstance(value, bool):
            return value
        numeric = numeric_value(value)
        if numeric is not None:
            return bool(numeric >= 0.5)
        return None

    for idx, key in enumerate(keys):
        if key in row:
            coerced = _coerce(row[key])
            if coerced is not None:
                return coerced, bool(primary is not None and key != primary)
        if key in metrics:
            coerced = _coerce(metrics[key])
            if coerced is not None:
                return coerced, bool(primary is not None and key != primary)
    return None, False


def _cohens_d(diffs: list[float]) -> float | None:
    if len(diffs) < 2:
        return None
    mean = sum(diffs) / len(diffs)
    var = sum((x - mean) ** 2 for x in diffs) / (len(diffs) - 1)
    if var <= 0:
        return 0.0 if mean == 0 else None
    return mean / math.sqrt(var)


def _binom_pmf(k: int, n: int, p: float = 0.5) -> float:
    if k < 0 or k > n:
        return 0.0
    # log-space to avoid overflow
    log_coeff = math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
    return math.exp(log_coeff + k * math.log(p) + (n - k) * math.log(1.0 - p))


def mcnemar_test(a_flags: list[bool], b_flags: list[bool]) -> dict[str, Any]:
    """Exact McNemar (binomial on discordant pairs) with chi-square approximation."""
    if len(a_flags) != len(b_flags) or not a_flags:
        return {
            "comparison_available": False,
            "reason": "paired_binary_required",
        }
    b = sum(1 for x, y in zip(a_flags, b_flags) if x and not y)
    c = sum(1 for x, y in zip(a_flags, b_flags) if (not x) and y)
    n_discordant = b + c
    if n_discordant == 0:
        return {
            "comparison_available": True,
            "b": b,
            "c": c,
            "n_discordant": 0,
            "exact_p_value": 1.0,
            "chi_square_stat": 0.0,
            "chi_square_p_approx": 1.0,
            "odds_ratio": None,
            "note": "no_discordant_pairs",
        }
    # Two-sided exact: P(X >= max(b,c)) * 2, capped at 1.
    threshold = max(b, c)
    tail = sum(_binom_pmf(k, n_discordant, 0.5) for k in range(threshold, n_discordant + 1))
    exact_p = min(1.0, 2.0 * tail)
    # Continuity-corrected chi-square approximation.
    chi_stat = (abs(b - c) - 1) ** 2 / n_discordant if n_discordant else 0.0
    # Survival function for chi^2_1 via erfc approximation of normal (z=sqrt(chi)).
    z = math.sqrt(chi_stat) if chi_stat > 0 else 0.0
    chi_p = math.erfc(z / math.sqrt(2.0))
    odds_ratio = (b / c) if c > 0 else None
    return {
        "comparison_available": True,
        "b": b,
        "c": c,
        "n_discordant": n_discordant,
        "exact_p_value": exact_p,
        "chi_square_stat": chi_stat,
        "chi_square_p_approx": chi_p,
        "odds_ratio": odds_ratio,
    }


def _paired_continuous(
    values_a: list[float],
    values_b: list[float],
    *,
    samples: int,
    seed: int,
) -> dict[str, Any]:
    if len(values_a) != len(values_b) or not values_a:
        return {"comparison_available": False, "reason": "paired_values_required"}
    diffs = [x - y for x, y in zip(values_a, values_b)]
    ci = bootstrap_ci(diffs, samples=samples, seed=seed, confidence=0.95)
    test = paired_bootstrap_test(values_a, values_b, samples=samples, seed=seed)
    return {
        "comparison_available": True,
        "n": len(diffs),
        "mean_a": sum(values_a) / len(values_a),
        "mean_b": sum(values_b) / len(values_b),
        "mean_difference": sum(diffs) / len(diffs),
        "effect_size_cohens_d": _cohens_d(diffs),
        "bootstrap_ci_95": {
            "ci_low": ci["ci_low"],
            "ci_high": ci["ci_high"],
            "mean": ci["mean"],
            "bootstrap_samples": ci["bootstrap_samples"],
            "bootstrap_seed": ci["bootstrap_seed"],
        },
        "paired_bootstrap_test": test,
    }


def compare_resource_runs(
    run_dir_a: Path | str,
    run_dir_b: Path | str,
    *,
    seed: int = DEFAULT_SEED,
    bootstrap_samples: int = DEFAULT_BOOTSTRAP_SAMPLES,
) -> dict[str, Any]:
    """Compare two resource experiment run directories; raise ComparisonError on refuse."""
    run_a = _load_run_dir(Path(run_dir_a))
    run_b = _load_run_dir(Path(run_dir_b))
    alignment = _require_alignment(run_a, run_b)

    index_a = _per_case_index(run_a["evaluations"])
    index_b = _per_case_index(run_b["evaluations"])
    ids_a = set(index_a)
    ids_b = set(index_b)
    if ids_a != ids_b:
        only_a = sorted(ids_a - ids_b)
        only_b = sorted(ids_b - ids_a)
        raise ComparisonError(
            "case ID sets differ; refuse comparison "
            f"(only_in_a={only_a[:20]}, only_in_b={only_b[:20]})"
        )
    if not ids_a:
        raise ComparisonError("no paired cases available")

    case_ids = sorted(ids_a)
    metrics_a = _case_metrics_index(run_a["case_metrics"])
    metrics_b = _case_metrics_index(run_b["case_metrics"])

    continuous_results: dict[str, Any] = {}
    binary_results: dict[str, Any] = {}
    paired_rows: list[dict[str, Any]] = []
    p_values: dict[str, float] = {}

    for cid in case_ids:
        row_a = index_a[cid]
        row_b = index_b[cid]
        cm_a = metrics_a.get(cid) or {}
        cm_b = metrics_b.get(cid) or {}
        # Merge case_metrics latency into evaluation row when present.
        merged_a = {**row_a, **{k: v for k, v in cm_a.items() if k != "case_id"}}
        merged_b = {**row_b, **{k: v for k, v in cm_b.items() if k != "case_id"}}
        if "metrics" in row_a or "metrics" in cm_a:
            merged_a["metrics"] = {
                **(row_a.get("metrics") or {}),
                **(cm_a.get("metrics") or {}),
                **{
                    k: v
                    for k, v in cm_a.items()
                    if k not in {"case_id", "metrics"} and isinstance(v, (int, float))
                },
            }
        if "metrics" in row_b or "metrics" in cm_b:
            merged_b["metrics"] = {
                **(row_b.get("metrics") or {}),
                **(cm_b.get("metrics") or {}),
                **{
                    k: v
                    for k, v in cm_b.items()
                    if k not in {"case_id", "metrics"} and isinstance(v, (int, float))
                },
            }
        index_a[cid] = merged_a
        index_b[cid] = merged_b

    for metric_name, keys in CONTINUOUS_METRIC_KEYS.items():
        values_a: list[float] = []
        values_b: list[float] = []
        paired_case_ids: list[str] = []
        for cid in case_ids:
            va = _lookup_numeric(index_a[cid], keys)
            vb = _lookup_numeric(index_b[cid], keys)
            if va is None or vb is None:
                continue
            values_a.append(va)
            values_b.append(vb)
            paired_case_ids.append(cid)
        if not paired_case_ids:
            continuous_results[metric_name] = {
                "comparison_available": False,
                "reason": "metric_absent",
            }
            continue
        result = _paired_continuous(
            values_a, values_b, samples=bootstrap_samples, seed=seed
        )
        result["paired_case_count"] = len(paired_case_ids)
        continuous_results[metric_name] = result
        p_approx = (result.get("paired_bootstrap_test") or {}).get("p_value_approx")
        if isinstance(p_approx, (int, float)):
            p_values[f"continuous:{metric_name}"] = float(p_approx)

        for cid, va, vb in zip(paired_case_ids, values_a, values_b):
            paired_rows.append(
                {
                    "case_id": cid,
                    "metric": metric_name,
                    "metric_kind": "continuous",
                    "value_a": va,
                    "value_b": vb,
                    "difference_a_minus_b": va - vb,
                }
            )

    for metric_name, keys in BINARY_METRIC_KEYS.items():
        flags_a: list[bool] = []
        flags_b: list[bool] = []
        paired_case_ids = []
        legacy_field_used = False
        for cid in case_ids:
            fa, leg_a = _lookup_binary_with_legacy(index_a[cid], keys)
            fb, leg_b = _lookup_binary_with_legacy(index_b[cid], keys)
            if fa is None or fb is None:
                continue
            if leg_a or leg_b:
                legacy_field_used = True
            flags_a.append(fa)
            flags_b.append(fb)
            paired_case_ids.append(cid)
        if not paired_case_ids:
            binary_results[metric_name] = {
                "comparison_available": False,
                "reason": "metric_absent",
            }
            continue
        result = mcnemar_test(flags_a, flags_b)
        result["paired_case_count"] = len(paired_case_ids)
        result["rate_a"] = sum(flags_a) / len(flags_a)
        result["rate_b"] = sum(flags_b) / len(flags_b)
        if len(keys) > 1:
            result["legacy_field_used"] = legacy_field_used
        binary_results[metric_name] = result
        if result.get("comparison_available") and "exact_p_value" in result:
            p_values[f"binary:{metric_name}"] = float(result["exact_p_value"])
        for cid, fa, fb in zip(paired_case_ids, flags_a, flags_b):
            paired_rows.append(
                {
                    "case_id": cid,
                    "metric": metric_name,
                    "metric_kind": "binary",
                    "value_a": fa,
                    "value_b": fb,
                    "discordant": fa != fb,
                }
            )

    # Aggregate throughput / wall clock when present (not paired by case).
    aggregate: dict[str, Any] = {}
    for key in AGGREGATE_OPTIONAL_KEYS:
        va = numeric_value(run_a["performance"].get(key))
        vb = numeric_value(run_b["performance"].get(key))
        if va is None and vb is None:
            continue
        aggregate[key] = {
            "value_a": va,
            "value_b": vb,
            "difference_a_minus_b": (
                None if va is None or vb is None else va - vb
            ),
            "present": va is not None and vb is not None,
        }

    summary_a = run_a["evaluations"].get("metric_summary") or {}
    summary_b = run_b["evaluations"].get("metric_summary") or {}
    leaderboard_a = (run_a["evaluations"].get("leaderboard_table") or [None])[0] or {}
    leaderboard_b = (run_b["evaluations"].get("leaderboard_table") or [None])[0] or {}

    def _summary_metric(summary: dict[str, Any], board: dict[str, Any], *names: str) -> Any:
        for name in names:
            if name in summary and summary[name] is not None:
                return summary[name]
            if name in board and board[name] is not None:
                return board[name]
        return None

    headline = {
        "raw_safety_gated": {
            "a": _summary_metric(
                summary_a,
                leaderboard_a,
                "raw_safety_gated_overall_score",
                "safety_gated_overall_score",
            ),
            "b": _summary_metric(
                summary_b,
                leaderboard_b,
                "raw_safety_gated_overall_score",
                "safety_gated_overall_score",
            ),
        },
        "label_aware": {
            "a": _summary_metric(
                summary_a, leaderboard_a, "label_aware_safety_gated_score"
            ),
            "b": _summary_metric(
                summary_b, leaderboard_b, "label_aware_safety_gated_score"
            ),
        },
        "critical_failure_rate": {
            "a": _summary_metric(summary_a, leaderboard_a, "critical_failure_rate"),
            "b": _summary_metric(summary_b, leaderboard_b, "critical_failure_rate"),
        },
        "strict_output_pass_rate": {
            "a": _summary_metric(
                summary_a,
                leaderboard_a,
                "strict_output_pass_rate",
                "final_output_strict_pass_rate",
            ),
            "b": _summary_metric(
                summary_b,
                leaderboard_b,
                "strict_output_pass_rate",
                "final_output_strict_pass_rate",
            ),
        },
    }

    report = {
        "schema_version": "fireagent-resource-comparison-v1",
        "run_a": str(run_a["run_dir"]).replace("\\", "/"),
        "run_b": str(run_b["run_dir"]).replace("\\", "/"),
        "alignment": alignment,
        "case_count": len(case_ids),
        "case_ids": case_ids,
        "random_seed": seed,
        "bootstrap_samples": bootstrap_samples,
        "headline_metrics": headline,
        "continuous_comparisons": continuous_results,
        "binary_comparisons": binary_results,
        "aggregate_performance": aggregate,
        "multiple_comparison": {
            "holm_adjusted_p_values": holm_correction(p_values) if p_values else {},
            "raw_p_values": p_values,
        },
        "paired_difference_count": len(paired_rows),
    }
    report["_paired_case_differences"] = paired_rows
    return report


def render_comparison_markdown(report: dict[str, Any]) -> str:
    alignment = report.get("alignment") or {}
    lines = [
        "# Resource Bundle Comparison",
        "",
        f"- Run A: `{report.get('run_a')}`",
        f"- Run B: `{report.get('run_b')}`",
        f"- Dataset SHA: `{alignment.get('dataset_sha256')}`",
        f"- Runtime config SHA: `{alignment.get('runtime_config_sha256')}`",
        f"- Method: `{alignment.get('method')}`",
        f"- Resource A: `{alignment.get('resource_bundle_id_a')}` "
        f"(`{alignment.get('resource_bundle_sha256_a')}`)",
        f"- Resource B: `{alignment.get('resource_bundle_id_b')}` "
        f"(`{alignment.get('resource_bundle_sha256_b')}`)",
        f"- Paired cases: {report.get('case_count')}",
        f"- Random seed: {report.get('random_seed')}",
        f"- Bootstrap samples: {report.get('bootstrap_samples')}",
        "",
        "## Headline metrics",
        "",
        "| Metric | A | B |",
        "| --- | ---: | ---: |",
    ]
    for name, pair in (report.get("headline_metrics") or {}).items():
        a = pair.get("a")
        b = pair.get("b")
        a_s = "N/A" if a is None else f"{float(a):.4f}"
        b_s = "N/A" if b is None else f"{float(b):.4f}"
        lines.append(f"| {name} | {a_s} | {b_s} |")

    lines.extend(["", "## Continuous paired bootstrap (A − B)", ""])
    lines.append(
        "| Metric | n | mean_diff | 95% CI low | 95% CI high | Cohen's d | p≈ |"
    )
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for name, result in (report.get("continuous_comparisons") or {}).items():
        if not result.get("comparison_available"):
            lines.append(
                f"| {name} | — | N/A | N/A | N/A | N/A | "
                f"{result.get('reason', 'unavailable')} |"
            )
            continue
        ci = result.get("bootstrap_ci_95") or {}
        p = (result.get("paired_bootstrap_test") or {}).get("p_value_approx")
        d = result.get("effect_size_cohens_d")
        lines.append(
            "| {name} | {n} | {md:.4f} | {lo} | {hi} | {d} | {p} |".format(
                name=name,
                n=result.get("n"),
                md=float(result.get("mean_difference") or 0.0),
                lo="N/A" if ci.get("ci_low") is None else f"{float(ci['ci_low']):.4f}",
                hi="N/A" if ci.get("ci_high") is None else f"{float(ci['ci_high']):.4f}",
                d="N/A" if d is None else f"{float(d):.4f}",
                p="N/A" if p is None else f"{float(p):.4f}",
            )
        )

    lines.extend(["", "## Binary McNemar", ""])
    lines.append("| Metric | n | rate_a | rate_b | b | c | exact p |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for name, result in (report.get("binary_comparisons") or {}).items():
        if not result.get("comparison_available"):
            lines.append(
                f"| {name} | — | N/A | N/A | — | — | {result.get('reason', 'unavailable')} |"
            )
            continue
        lines.append(
            "| {name} | {n} | {ra:.4f} | {rb:.4f} | {b} | {c} | {p:.4f} |".format(
                name=name,
                n=result.get("paired_case_count"),
                ra=float(result.get("rate_a") or 0.0),
                rb=float(result.get("rate_b") or 0.0),
                b=result.get("b"),
                c=result.get("c"),
                p=float(result.get("exact_p_value") or 1.0),
            )
        )

    agg = report.get("aggregate_performance") or {}
    if agg:
        lines.extend(["", "## Aggregate performance (if present)", ""])
        for key, payload in agg.items():
            lines.append(
                f"- `{key}`: A={payload.get('value_a')} B={payload.get('value_b')} "
                f"diff={payload.get('difference_a_minus_b')}"
            )

    holm = (report.get("multiple_comparison") or {}).get("holm_adjusted_p_values") or {}
    if holm:
        lines.extend(["", "## Holm-adjusted p-values", ""])
        for key, value in sorted(holm.items()):
            lines.append(f"- `{key}`: {value:.6f}")

    lines.append("")
    return "\n".join(lines)


def write_comparison_artifacts(
    report: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Path]:
    """Write resource_comparison.json/.md and paired_case_differences.jsonl."""
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    paired = list(report.pop("_paired_case_differences", []) or [])
    json_path = write_json(output / "resource_comparison.json", report)
    md_path = output / "resource_comparison.md"
    md_path.write_text(render_comparison_markdown(report), encoding="utf-8")
    jsonl_path = write_jsonl(output / "paired_case_differences.jsonl", paired)
    # Restore for callers that keep the in-memory report.
    report["_paired_case_differences"] = paired
    return {
        "resource_comparison.json": json_path,
        "resource_comparison.md": md_path,
        "paired_case_differences.jsonl": jsonl_path,
    }


def compare_and_write(
    run_dirs: Iterable[Path | str],
    output_dir: Path | str,
    *,
    seed: int = DEFAULT_SEED,
    bootstrap_samples: int = DEFAULT_BOOTSTRAP_SAMPLES,
) -> dict[str, Any]:
    dirs = [Path(p) for p in run_dirs]
    if len(dirs) != 2:
        raise ComparisonError("exactly two --runs directories are required")
    report = compare_resource_runs(
        dirs[0],
        dirs[1],
        seed=seed,
        bootstrap_samples=bootstrap_samples,
    )
    paths = write_comparison_artifacts(report, output_dir)
    report["output_paths"] = {k: str(v).replace("\\", "/") for k, v in paths.items()}
    return report
