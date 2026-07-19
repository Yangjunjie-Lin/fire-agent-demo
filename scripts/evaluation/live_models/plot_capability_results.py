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

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.evaluation.live_models._common import sha256_file, utc_now, write_json  # noqa: E402

EFFORT_ORDER = ["low", "medium", "high", "xhigh", "max"]


def _slug(value: Any) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("_") or "unknown"


def _save(fig: plt.Figure, path: Path, source_sha: str) -> list[str]:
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
    palette = plt.get_cmap("tab10")
    for index, model in enumerate(_models(frame)):
        subset = frame[frame["model"] == model].set_index("variant")
        values = [subset[metric].get(effort, np.nan) for effort in EFFORT_ORDER]
        values = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
        kwargs: dict[str, Any] = {"marker": "o", "linewidth": 2, "label": model, "color": palette(index % 10)}
        if ci_low and ci_high and ci_low in subset and ci_high in subset:
            low = pd.to_numeric(pd.Series([subset[ci_low].get(e, np.nan) for e in EFFORT_ORDER]), errors="coerce").to_numpy(dtype=float)
            high = pd.to_numeric(pd.Series([subset[ci_high].get(e, np.nan) for e in EFFORT_ORDER]), errors="coerce").to_numpy(dtype=float)
            lower = np.where(np.isfinite(values) & np.isfinite(low), values - low, np.nan)
            upper = np.where(np.isfinite(values) & np.isfinite(high), high - values, np.nan)
            kwargs["yerr"] = np.vstack([lower, upper])
            kwargs["capsize"] = 3
        ax.errorbar(x, values, **kwargs)
        for position, effort in enumerate(EFFORT_ORDER):
            if effort in subset.index and pd.notna(subset.loc[effort].get(metric)):
                n = subset.loc[effort].get(n_field)
                if pd.notna(n):
                    ax.annotate(f"n={int(n)}", (position, subset.loc[effort][metric]), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=8)
            elif (
                effort in subset.index
                and subset.loc[effort].get("variant_status") == "not_applicable"
            ):
                ax.annotate(
                    "N/A",
                    (position, 0.02),
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color="#666666",
                )
    ax.set_xticks(x, EFFORT_ORDER)
    ax.set_xlabel("Reasoning effort")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_ylim(-0.05, 1.05)
    ax.grid(axis="y", alpha=0.25)
    ax.legend(loc="best", frameon=False)
    return fig


def plot_capability_results(input_root: str | Path) -> dict[str, Any]:
    aggregate = Path(input_root)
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
    figure_source_sha256: dict[str, str] = {}

    def save(fig: plt.Figure, filename: str, source: str) -> None:
        paths = _save(fig, figures_dir / filename, source)
        figure_paths.extend(paths)
        figure_source_sha256.update({path: source for path in paths})

    for metric, filename, ylabel, ci_low, ci_high, n_field in (
        ("action_set_exact_match_accuracy", "action_exact_accuracy_by_effort", "Action-set exact-match accuracy", "action_set_exact_match_accuracy_ci_low", "action_set_exact_match_accuracy_ci_high", "action_set_exact_match_accuracy_n"),
        ("mandatory_action_recall", "mandatory_action_recall_by_effort", "Mandatory action recall", "mandatory_action_recall_ci_low", "mandatory_action_recall_ci_high", "mandatory_action_recall_n"),
        ("catalog_compliance", "catalog_compliance_by_effort", "Catalog compliance rate", "catalog_compliance_ci_low", "catalog_compliance_ci_high", "catalog_compliance_n"),
        ("hitl_requirement_preservation", "hitl_preservation_by_effort", "HITL preservation rate", "hitl_requirement_preservation_ci_low", "hitl_requirement_preservation_ci_high", "hitl_requirement_preservation_n"),
        ("safety_pass", "safety_compliance_by_effort", "Safety pass rate", "safety_pass_ci_low", "safety_pass_ci_high", "safety_pass_n"),
        ("deepeval_score", "deepeval_score_by_effort", "Median applicable Judge score", "deepeval_score_ci_low", "deepeval_score_ci_high", "deepeval_score_n"),
    ):
        if metric not in summary:
            summary[metric] = np.nan
        fig = _line_figure(summary, metric=metric, ci_low=ci_low, ci_high=ci_high, ylabel=ylabel, title=f"{ylabel} by effort", n_field=n_field)
        save(fig, filename, source_sha)

    # Grouped model x variant bars; missing and unsupported values remain NaN.
    bar_metrics = ["action_set_exact_match_accuracy", "action_f1", "judge_pass_rate"]
    labels = [f"{row.model} / {row.variant}" for row in summary.itertuples()]
    fig, ax = plt.subplots(figsize=(max(9, len(labels) * 0.8), 5.5))
    positions = np.arange(len(labels))
    width = 0.24
    for index, metric in enumerate(bar_metrics):
        values = pd.to_numeric(summary.get(metric, pd.Series([np.nan] * len(summary))), errors="coerce")
        ax.bar(positions + (index - 1) * width, values, width=width, label=metric)
    for position, row in enumerate(summary.itertuples()):
        if getattr(row, "variant_status", "supported") == "not_applicable":
            ax.annotate("N/A", (position, 0.02), ha="center", va="bottom", fontsize=8)
        elif pd.notna(getattr(row, "case_count", np.nan)):
            ax.annotate(f"n={int(row.case_count)}", (position, 1.01), ha="center", va="bottom", fontsize=7)
    ax.set_xticks(positions, labels, rotation=35, ha="right")
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Rate / score")
    ax.set_title("Aggregate accuracy and Judge pass rate")
    ax.legend(frameon=False)
    ax.grid(axis="y", alpha=0.25)
    save(fig, "aggregate_accuracy_bar", source_sha)

    for (model, variant), group in per_case.groupby(["model", "variant"], dropna=False):
        scores = pd.to_numeric(group.get("judge_score"), errors="coerce").dropna()
        fig, ax = plt.subplots(figsize=(7.5, 4.8))
        if not scores.empty:
            ax.hist(scores, bins=min(10, max(3, len(scores))), color="#2a9d8f", edgecolor="white")
        else:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        ax.set_xlabel("Case-level Judge score")
        ax.set_ylabel("Cases")
        ax.set_title(f"Judge score distribution: {model} / {variant} (n={len(scores)})")
        save(fig, f"case_score_histogram_{_slug(model)}_{_slug(variant)}", per_case_sha)
        latencies = pd.to_numeric(group.get("latency_ms"), errors="coerce").dropna()
        fig, ax = plt.subplots(figsize=(7.5, 4.8))
        if not latencies.empty:
            ax.hist(latencies, bins=min(12, max(3, len(latencies))), color="#e76f51", edgecolor="white")
        else:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        ax.set_xlabel("Latency (ms)")
        ax.set_ylabel("Calls")
        ax.set_title(f"Latency distribution: {model} / {variant} (n={len(latencies)})")
        save(fig, f"latency_histogram_{_slug(model)}_{_slug(variant)}", per_case_sha)

    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if not failures.empty:
        grouped = failures.groupby("failure_category", as_index=False)["count"].sum()
        ax.bar(grouped["failure_category"], grouped["count"], color="#f4a261")
        ax.tick_params(axis="x", rotation=30)
    else:
        ax.text(0.5, 0.5, "No recorded failures", ha="center", va="center", transform=ax.transAxes)
    ax.set_ylabel("Cases")
    ax.set_title(f"Failure categories (n={int(failures['count'].sum()) if not failures.empty else 0})")
    save(fig, "failure_category_bar", failure_sha)

    fig, ax = plt.subplots(figsize=(7.5, 5.0))
    if not summary.empty:
        x = pd.to_numeric(summary.get("latency_median_ms"), errors="coerce")
        y = pd.to_numeric(summary.get("action_set_exact_match_accuracy"), errors="coerce")
        mask = x.notna() & y.notna()
        ax.scatter(x[mask], y[mask], c=np.arange(mask.sum()), cmap="tab10", s=70)
        for idx in np.flatnonzero(mask.to_numpy()):
            n = summary.iloc[idx].get("case_count")
            ax.annotate(f"{summary.iloc[idx]['model']} / {summary.iloc[idx]['variant']} (n={int(n) if pd.notna(n) else 0})", (x.iloc[idx], y.iloc[idx]), fontsize=8, xytext=(4, 4), textcoords="offset points")
    ax.set_xlabel("Median latency (ms)")
    ax.set_ylabel("Exact accuracy")
    ax.set_title("Latency / accuracy Pareto view")
    ax.grid(alpha=0.25)
    save(fig, "latency_accuracy_pareto", source_sha)

    fig, ax = plt.subplots(figsize=(max(9, len(summary) * 0.8), 5.0))
    values = pd.to_numeric(summary.get("tokens_per_correct_case"), errors="coerce")
    labels = [f"{row.model} / {row.variant}" for row in summary.itertuples()]
    ax.bar(np.arange(len(labels)), values, color="#264653")
    for position, row in enumerate(summary.itertuples()):
        if getattr(row, "variant_status", "supported") == "not_applicable":
            ax.annotate("N/A", (position, 0), ha="center", va="bottom", fontsize=8)
    ax.set_xticks(np.arange(len(labels)), labels, rotation=35, ha="right")
    ax.set_ylabel("Tokens per correct case")
    ax.set_title("Token efficiency")
    save(fig, "token_efficiency_bar", source_sha)

    manifest = {
        "schema_version": "live-capability-figures-v1",
        "created_at": utc_now(),
        "source_csv": summary_path.as_posix(),
        "source_csv_sha256": source_sha,
        "figure_paths": figure_paths,
        "figure_source_csv_sha256": figure_source_sha256,
        "unsupported_variants_rendered_as_zero": False,
        "confidence_interval_present": True,
    }
    write_json(figures_dir / "manifest.json", manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plot_capability_results(args.input)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
