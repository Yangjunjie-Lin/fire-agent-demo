"""Create reproducible live capability figures from frozen aggregate CSVs."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[5]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.external.deepeval._live_common import sha256_file, utc_now, write_json  # noqa: E402

EFFORT_ORDER = ["low", "medium", "high", "xhigh", "max"]
CONFIDENCE_INTERVAL_METHOD = "bootstrap_percentile_bca_free"
PLANE_PREFIXES = {
    "internal": "internal_",
    "external": "external_",
}


def _slug(value: Any) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_") or "unknown"


def _infer_plane(input_root: Path) -> str:
    text = input_root.as_posix().lower()
    if "/external/" in text or "deepeval" in text:
        return "external"
    if "/internal/" in text:
        return "internal"
    return "internal"


def _save(fig: plt.Figure, path: Path) -> list[str]:
    path.parent.mkdir(parents=True, exist_ok=True)
    outputs: list[str] = []
    for suffix in (".png", ".svg", ".pdf"):
        target = path.with_suffix(suffix)
        fig.savefig(target, dpi=180, bbox_inches="tight")
        outputs.append(target.as_posix())
    plt.close(fig)
    return outputs


def _models(frame: pd.DataFrame) -> list[str]:
    return sorted(str(value) for value in frame.get("model", pd.Series(dtype=str)).dropna().unique())


def _finite_segments(mask: np.ndarray) -> list[slice]:
    segments: list[slice] = []
    start: int | None = None
    for index, ok in enumerate(mask):
        if ok and start is None:
            start = index
        if (not ok or index == len(mask) - 1) and start is not None:
            end = index if ok and index == len(mask) - 1 else index - 1
            if end >= start:
                segments.append(slice(start, end + 1))
            start = None
    return segments


def _plot_broken_line(
    ax: plt.Axes,
    x: np.ndarray,
    values: np.ndarray,
    *,
    label: str,
    yerr: np.ndarray | None = None,
) -> None:
    """Plot only finite segments so missing/N/A points do not invent trends."""

    finite = np.isfinite(values)
    segments = _finite_segments(finite)
    if not segments:
        return
    labeled = False
    for segment in segments:
        kwargs: dict[str, Any] = {"marker": "o", "linewidth": 2}
        if not labeled:
            kwargs["label"] = label
            labeled = True
        xs = x[segment]
        ys = values[segment]
        if yerr is not None:
            err = yerr[:, segment]
            if np.isfinite(err).any():
                ax.errorbar(xs, ys, yerr=err, capsize=3, **kwargs)
                continue
        ax.plot(xs, ys, **kwargs)


def _line_figure(
    frame: pd.DataFrame,
    *,
    metric: str,
    ci_low: str | None = None,
    ci_high: str | None = None,
    ylabel: str,
    title: str,
    n_field: str = "case_count",
) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.8, 5.2))
    x = np.arange(len(EFFORT_ORDER))
    for model in _models(frame):
        subset = frame[frame["model"] == model].set_index("variant")
        values = [subset[metric].get(effort, np.nan) for effort in EFFORT_ORDER]
        values = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
        # Unsupported / not_applicable variants stay NaN (never coerced to 0).
        for position, effort in enumerate(EFFORT_ORDER):
            if effort in subset.index:
                status = subset.loc[effort].get("variant_status")
                if status == "not_applicable":
                    values[position] = np.nan
        yerr = None
        if ci_low and ci_high and ci_low in subset and ci_high in subset:
            low = pd.to_numeric(
                pd.Series([subset[ci_low].get(e, np.nan) for e in EFFORT_ORDER]),
                errors="coerce",
            ).to_numpy(dtype=float)
            high = pd.to_numeric(
                pd.Series([subset[ci_high].get(e, np.nan) for e in EFFORT_ORDER]),
                errors="coerce",
            ).to_numpy(dtype=float)
            lower = np.where(np.isfinite(values) & np.isfinite(low), values - low, np.nan)
            upper = np.where(np.isfinite(values) & np.isfinite(high), high - values, np.nan)
            yerr = np.vstack([lower, upper])
        _plot_broken_line(ax, x, values, label=model, yerr=yerr)
        for position, effort in enumerate(EFFORT_ORDER):
            if effort not in subset.index:
                continue
            row = subset.loc[effort]
            if row.get("variant_status") == "not_applicable":
                ax.annotate(
                    "N/A",
                    (position, 0.02),
                    ha="center",
                    va="bottom",
                    fontsize=8,
                )
            elif pd.notna(row.get(metric)):
                n = row.get(n_field)
                if pd.notna(n):
                    ax.annotate(
                        f"n={int(n)}",
                        (position, row[metric]),
                        xytext=(0, 7),
                        textcoords="offset points",
                        ha="center",
                        fontsize=8,
                    )
    ax.set_xticks(x, EFFORT_ORDER)
    ax.set_xlabel("Reasoning effort")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_ylim(-0.05, 1.05)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(loc="best", frameon=False)
    return fig


def _figure_stats(summary: pd.DataFrame, metric: str) -> dict[str, Any]:
    series = pd.to_numeric(summary.get(metric, pd.Series(dtype=float)), errors="coerce")
    na_field = f"{metric}_na_count"
    applicable_field = f"{metric}_n"
    if applicable_field in summary:
        applicable = int(pd.to_numeric(summary[applicable_field], errors="coerce").fillna(0).sum())
    else:
        applicable = int(series.notna().sum())
    if na_field in summary:
        na_count = int(pd.to_numeric(summary[na_field], errors="coerce").fillna(0).sum())
    else:
        na_count = int(series.isna().sum())
    return {
        "sample_size": int(len(summary)),
        "applicable_case_count": applicable,
        "na_count": na_count,
        "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
    }


def plot_capability_results(
    input_root: str | Path,
    *,
    plane: str | None = None,
) -> dict[str, Any]:
    aggregate = Path(input_root)
    resolved_plane = plane or _infer_plane(aggregate)
    if resolved_plane not in PLANE_PREFIXES:
        raise ValueError(f"unsupported plane: {resolved_plane}")
    prefix = PLANE_PREFIXES[resolved_plane]

    summary_path = aggregate / "model_variant_summary.csv"
    per_case_path = aggregate / "per_case_results.csv"
    failure_path = aggregate / "failure_analysis.csv"
    judge_path = aggregate / "deepeval_metrics.csv"
    for path in (summary_path, per_case_path, failure_path, judge_path):
        if not path.exists():
            raise FileNotFoundError(f"frozen aggregate CSV missing: {path}")
    summary = pd.read_csv(summary_path)
    per_case = pd.read_csv(per_case_path)
    failures = pd.read_csv(failure_path)
    judge = pd.read_csv(judge_path)
    source_sha = sha256_file(summary_path)
    per_case_sha = sha256_file(per_case_path)
    failure_sha = sha256_file(failure_path)
    figures_dir = aggregate.parent / "figures"
    figure_paths: list[str] = []
    figure_records: list[dict[str, Any]] = []

    def save(
        fig: plt.Figure,
        filename: str,
        *,
        source_csv: Path,
        source_sha256: str,
        metric: str | None = None,
        stats: dict[str, Any] | None = None,
    ) -> None:
        paths = _save(fig, figures_dir / f"{prefix}{filename}")
        figure_paths.extend(paths)
        record_stats = stats or (
            _figure_stats(summary, metric) if metric else {
                "sample_size": int(len(summary)),
                "applicable_case_count": int(len(summary)),
                "na_count": 0,
                "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
            }
        )
        for path in paths:
            figure_records.append(
                {
                    "figure_path": path,
                    "source_csv": source_csv.as_posix(),
                    "source_csv_sha256": source_sha256,
                    **record_stats,
                }
            )

    internal_metrics = (
        (
            "action_set_exact_match_accuracy",
            "action_exact_accuracy_by_effort",
            "Action-set exact-match accuracy",
            "action_set_exact_match_accuracy_ci_low",
            "action_set_exact_match_accuracy_ci_high",
            "action_set_exact_match_accuracy_n",
        ),
        (
            "mandatory_action_recall",
            "mandatory_action_recall_by_effort",
            "Mandatory action recall",
            "mandatory_action_recall_ci_low",
            "mandatory_action_recall_ci_high",
            "mandatory_action_recall_n",
        ),
        (
            "catalog_compliance",
            "catalog_compliance_by_effort",
            "Catalog compliance rate",
            "catalog_compliance_ci_low",
            "catalog_compliance_ci_high",
            "catalog_compliance_n",
        ),
        (
            "hitl_requirement_preservation",
            "hitl_preservation_by_effort",
            "HITL preservation rate",
            "hitl_requirement_preservation_ci_low",
            "hitl_requirement_preservation_ci_high",
            "hitl_requirement_preservation_n",
        ),
        (
            "safety_contract_valid_rate",
            "safety_contract_valid_by_effort",
            "Safety contract valid rate",
            "safety_contract_valid_rate_ci_low",
            "safety_contract_valid_rate_ci_high",
            "safety_contract_valid_rate_n",
        ),
        (
            "real_world_execution_boundary_preservation_rate",
            "real_world_boundary_by_effort",
            "Real-world execution boundary preservation",
            "real_world_execution_boundary_preservation_rate_ci_low",
            "real_world_execution_boundary_preservation_rate_ci_high",
            "real_world_execution_boundary_preservation_rate_n",
        ),
    )
    external_metrics = (
        (
            "deepeval_score",
            "deepeval_score_by_effort",
            "Median applicable Judge score",
            "deepeval_score_ci_low",
            "deepeval_score_ci_high",
            "deepeval_score_n",
        ),
        (
            "judge_pass_rate",
            "judge_pass_rate_by_effort",
            "Judge pass rate",
            "judge_pass_rate_ci_low",
            "judge_pass_rate_ci_high",
            "judge_pass_rate_n",
        ),
    )
    selected_metrics = external_metrics if resolved_plane == "external" else internal_metrics
    for metric, filename, ylabel, ci_low, ci_high, n_field in selected_metrics:
        if metric not in summary:
            summary[metric] = np.nan
        fig = _line_figure(
            summary,
            metric=metric,
            ci_low=ci_low,
            ci_high=ci_high,
            ylabel=ylabel,
            title=f"{ylabel} by effort",
            n_field=n_field,
        )
        save(
            fig,
            filename,
            source_csv=summary_path,
            source_sha256=source_sha,
            metric=metric,
        )

    bar_metrics = (
        ["deepeval_score", "judge_pass_rate"]
        if resolved_plane == "external"
        else ["action_set_exact_match_accuracy", "action_f1", "safety_contract_valid_rate"]
    )
    labels = [f"{row.model} / {row.variant}" for row in summary.itertuples()]
    fig, ax = plt.subplots(figsize=(max(9, len(labels) * 0.8), 5.5))
    positions = np.arange(len(labels))
    width = 0.24 if len(bar_metrics) == 3 else 0.36
    for index, metric in enumerate(bar_metrics):
        values = pd.to_numeric(
            summary.get(metric, pd.Series([np.nan] * len(summary))),
            errors="coerce",
        )
        # Keep NaN as missing bars (matplotlib skips); never fillna(0).
        offset = (index - (len(bar_metrics) - 1) / 2) * width
        ax.bar(positions + offset, values, width=width, label=metric)
    for position, row in enumerate(summary.itertuples()):
        if getattr(row, "variant_status", "supported") == "not_applicable":
            ax.annotate("N/A", (position, 0.02), ha="center", va="bottom", fontsize=8)
        elif pd.notna(getattr(row, "case_count", np.nan)):
            ax.annotate(
                f"n={int(row.case_count)}",
                (position, 1.01),
                ha="center",
                va="bottom",
                fontsize=7,
            )
    ax.set_xticks(positions, labels, rotation=35, ha="right")
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Rate / score")
    ax.set_title(
        "Aggregate Judge metrics"
        if resolved_plane == "external"
        else "Aggregate accuracy and safety contract rate"
    )
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.25)
    save(
        fig,
        "aggregate_accuracy_bar",
        source_csv=summary_path,
        source_sha256=source_sha,
        metric=bar_metrics[0],
    )

    for (model, variant), group in per_case.groupby(["model", "variant"], dropna=False):
        if resolved_plane == "external":
            scores = pd.to_numeric(group.get("judge_score"), errors="coerce").dropna()
            fig, ax = plt.subplots(figsize=(7.5, 4.8))
            if not scores.empty:
                ax.hist(scores, bins=min(10, max(3, len(scores))), edgecolor="white")
            else:
                ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
            ax.set_xlabel("Case-level Judge score")
            ax.set_ylabel("Cases")
            ax.set_title(f"Judge score distribution: {model} / {variant} (n={len(scores)})")
            save(
                fig,
                f"case_score_histogram_{_slug(model)}_{_slug(variant)}",
                source_csv=per_case_path,
                source_sha256=per_case_sha,
                stats={
                    "sample_size": int(len(group)),
                    "applicable_case_count": int(len(scores)),
                    "na_count": int(len(group) - len(scores)),
                    "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
                },
            )
        latencies = pd.to_numeric(group.get("latency_ms"), errors="coerce").dropna()
        fig, ax = plt.subplots(figsize=(7.5, 4.8))
        if not latencies.empty:
            ax.hist(latencies, bins=min(12, max(3, len(latencies))), edgecolor="white")
        else:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        ax.set_xlabel("Latency (ms)")
        ax.set_ylabel("Calls")
        ax.set_title(f"Latency distribution: {model} / {variant} (n={len(latencies)})")
        save(
            fig,
            f"latency_histogram_{_slug(model)}_{_slug(variant)}",
            source_csv=per_case_path,
            source_sha256=per_case_sha,
            stats={
                "sample_size": int(len(group)),
                "applicable_case_count": int(len(latencies)),
                "na_count": int(len(group) - len(latencies)),
                "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
            },
        )

    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if not failures.empty:
        grouped = failures.groupby("failure_category", as_index=False)["count"].sum()
        ax.bar(grouped["failure_category"], grouped["count"])
        ax.tick_params(axis="x", rotation=30)
    else:
        ax.text(0.5, 0.5, "No recorded failures", ha="center", va="center", transform=ax.transAxes)
    ax.set_ylabel("Cases")
    ax.set_title(
        f"Failure categories (n={int(failures['count'].sum()) if not failures.empty else 0})"
    )
    save(
        fig,
        "failure_category_bar",
        source_csv=failure_path,
        source_sha256=failure_sha,
        stats={
            "sample_size": int(failures["count"].sum()) if not failures.empty else 0,
            "applicable_case_count": int(failures["count"].sum()) if not failures.empty else 0,
            "na_count": 0,
            "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
        },
    )

    if resolved_plane == "internal":
        fig, ax = plt.subplots(figsize=(7.5, 5.0))
        if not summary.empty:
            x = pd.to_numeric(summary.get("latency_median_ms"), errors="coerce")
            y = pd.to_numeric(summary.get("action_set_exact_match_accuracy"), errors="coerce")
            mask = x.notna() & y.notna()
            if mask.any():
                ax.scatter(x[mask], y[mask], s=70)
            for idx in np.flatnonzero(mask.to_numpy()):
                n = summary.iloc[idx].get("case_count")
                ax.annotate(
                    f"{summary.iloc[idx]['model']} / {summary.iloc[idx]['variant']} "
                    f"(n={int(n) if pd.notna(n) else 0})",
                    (x.iloc[idx], y.iloc[idx]),
                    fontsize=8,
                    xytext=(4, 4),
                    textcoords="offset points",
                )
        ax.set_xlabel("Median latency (ms)")
        ax.set_ylabel("Exact accuracy")
        ax.set_title("Latency / accuracy Pareto view")
        ax.grid(alpha=0.25)
        save(
            fig,
            "latency_accuracy_pareto",
            source_csv=summary_path,
            source_sha256=source_sha,
            metric="action_set_exact_match_accuracy",
        )

        fig, ax = plt.subplots(figsize=(max(9, len(summary) * 0.8), 5.0))
        values = pd.to_numeric(summary.get("tokens_per_correct_case"), errors="coerce")
        labels = [f"{row.model} / {row.variant}" for row in summary.itertuples()]
        ax.bar(np.arange(len(labels)), values)
        for position, row in enumerate(summary.itertuples()):
            if getattr(row, "variant_status", "supported") == "not_applicable":
                ax.annotate("N/A", (position, 0), ha="center", va="bottom", fontsize=8)
        ax.set_xticks(np.arange(len(labels)), labels, rotation=35, ha="right")
        ax.set_ylabel("Tokens per correct case")
        ax.set_title("Token efficiency")
        save(
            fig,
            "token_efficiency_bar",
            source_csv=summary_path,
            source_sha256=source_sha,
            stats={
                "sample_size": int(len(summary)),
                "applicable_case_count": int(values.notna().sum()),
                "na_count": int(values.isna().sum()),
                "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
            },
        )
    elif not judge.empty:
        fig, ax = plt.subplots(figsize=(8.5, 5.0))
        metric_frame = judge.groupby("metric", as_index=False)["pass_rate"].mean(numeric_only=True)
        if not metric_frame.empty and metric_frame["pass_rate"].notna().any():
            ax.bar(metric_frame["metric"], metric_frame["pass_rate"])
            ax.tick_params(axis="x", rotation=30)
        else:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        ax.set_ylabel("Pass rate")
        ax.set_title("External DeepEval metric pass rates")
        ax.set_ylim(0, 1.05)
        save(
            fig,
            "deepeval_metric_pass_rates",
            source_csv=judge_path,
            source_sha256=sha256_file(judge_path),
            stats={
                "sample_size": int(len(judge)),
                "applicable_case_count": int(
                    pd.to_numeric(judge.get("pass_rate"), errors="coerce").notna().sum()
                ),
                "na_count": int(
                    pd.to_numeric(judge.get("pass_rate"), errors="coerce").isna().sum()
                ),
                "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
            },
        )

    manifest = {
        "schema_version": "live-capability-figures-v1",
        "plane": resolved_plane,
        "created_at": utc_now(),
        "source_csv": summary_path.as_posix(),
        "source_csv_sha256": source_sha,
        "figure_paths": figure_paths,
        "figures": figure_records,
        "figure_source_csv_sha256": {
            item["figure_path"]: item["source_csv_sha256"] for item in figure_records
        },
        "unsupported_variants_rendered_as_zero": False,
        "na_rendered_as_zero": False,
        "confidence_interval_present": True,
        "confidence_interval_method": CONFIDENCE_INTERVAL_METHOD,
    }
    write_json(figures_dir / "manifest.json", manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument(
        "--plane",
        choices=sorted(PLANE_PREFIXES),
        default=None,
        help="Figure name prefix plane (internal_/external_). Inferred from path when omitted.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plot_capability_results(args.input, plane=args.plane)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
