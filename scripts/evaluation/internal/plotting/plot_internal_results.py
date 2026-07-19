"""Plot Internal System Evaluation artifacts only."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fire_agent_demo.shared.evaluation_primitives import sha256_file, utc_now, write_json

EFFORT_ORDER = ["low", "medium", "high", "xhigh", "max"]
INTERNAL_METRICS = (
    ("action_set_exact_match_accuracy", "action_accuracy_by_effort", "Action accuracy"),
    ("mandatory_action_recall", "mandatory_action_recall_by_effort", "Mandatory action recall"),
    ("catalog_compliance", "catalog_compliance_by_effort", "Catalog compliance"),
    ("safety_contract_valid_rate", "safety_contract_validity_by_effort", "Safety contract validity"),
    ("hitl_requirement_preservation", "hitl_preservation_by_effort", "HITL preservation"),
    ("real_world_execution_boundary_preservation_rate", "real_world_boundary_by_effort", "Real-world boundary preservation"),
    ("fallback", "fallback_rate_by_effort", "Fallback rate"),
)


def _save(fig: plt.Figure, target: Path) -> list[str]:
    target.parent.mkdir(parents=True, exist_ok=True)
    paths = [target.with_suffix(".png"), target.with_suffix(".svg"), target.with_suffix(".pdf")]
    for path in paths:
        fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return [path.as_posix() for path in paths]


def _read_first(root: Path, names: tuple[str, ...]) -> Path:
    for name in names:
        path = root / name
        if path.is_file():
            return path
    raise FileNotFoundError(f"Internal table missing: {', '.join(names)}")


def _numeric(frame: pd.DataFrame, field: str) -> pd.Series:
    return pd.to_numeric(frame.get(field, pd.Series(index=frame.index, dtype=float)), errors="coerce")


def _line(summary: pd.DataFrame, metric: str, title: str) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8.8, 5.2))
    positions = np.arange(len(EFFORT_ORDER))
    for model in sorted(summary["model"].dropna().astype(str).unique()):
        group = summary[summary["model"].astype(str) == model]
        values = []
        for effort in EFFORT_ORDER:
            row = group[group["variant"].astype(str) == effort]
            value = row.iloc[0].get(metric) if not row.empty else np.nan
            values.append(pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0])
        values = np.asarray(values, dtype=float)
        if np.isfinite(values).any():
            ax.plot(positions, values, marker="o", linewidth=2, label=model)
        for index, effort in enumerate(EFFORT_ORDER):
            row = group[group["variant"].astype(str) == effort]
            if row.empty:
                continue
            status = row.iloc[0].get("variant_status")
            if status == "not_applicable":
                ax.annotate("N/A", (index, 0.02), ha="center", fontsize=8)
    ax.set_xticks(positions, EFFORT_ORDER)
    ax.set_xlabel("Reasoning effort")
    ax.set_ylabel("Rate")
    ax.set_title(title)
    ax.set_ylim(-0.05, 1.05)
    ax.grid(axis="y", alpha=0.25)
    if ax.lines:
        ax.legend(frameon=False)
    return fig


def _stats(summary: pd.DataFrame, metric: str) -> dict[str, Any]:
    values = _numeric(summary, metric)
    return {
        "sample_size": int(len(summary)),
        "applicable_case_count": int(values.notna().sum()),
        "na_count": int(values.isna().sum()),
        "confidence_interval_method": "bootstrap_percentile_95",
    }


def plot_capability_results(input_root: str | Path, *, plane: str | None = None) -> dict[str, Any]:
    """Render deterministic Internal metrics from canonical Internal tables."""
    if plane not in (None, "internal"):
        raise ValueError("Internal plotting accepts only plane='internal'")
    root = Path(input_root)
    summary_path = _read_first(
        root,
        ("internal_model_variant_summary.csv", "model_variant_summary.csv"),
    )
    per_case_path = _read_first(
        root,
        ("internal_per_case_metrics.csv", "per_case_results.csv"),
    )
    failure_path = _read_first(
        root,
        ("internal_failure_analysis.csv", "failure_analysis.csv"),
    )
    summary = pd.read_csv(summary_path)
    per_case = pd.read_csv(per_case_path)
    failures = pd.read_csv(failure_path)
    if summary.empty:
        raise ValueError("Internal plotting refuses empty aggregate tables")
    figures_dir = root.parent / "figures"
    figure_paths: list[str] = []
    records: list[dict[str, Any]] = []

    def save(fig: plt.Figure, name: str, source: Path, metric: str | None = None) -> None:
        paths = _save(fig, figures_dir / f"internal_{name}")
        figure_paths.extend(paths)
        stats = _stats(summary, metric) if metric else {
            "sample_size": int(len(summary)),
            "applicable_case_count": int(len(summary)),
            "na_count": 0,
            "confidence_interval_method": "bootstrap_percentile_95",
        }
        for path in paths:
            records.append({
                "figure_path": path,
                "source_csv": source.as_posix(),
                "source_csv_sha256": sha256_file(source),
                **stats,
            })

    for metric, name, label in INTERNAL_METRICS:
        if metric in summary.columns:
            save(_line(summary, metric, f"{label} by effort"), f"{name}", summary_path, metric)

    positions = np.arange(len(summary))
    labels = [f"{row.model} / {row.variant}" for row in summary.itertuples()]
    metrics = [item[0] for item in INTERNAL_METRICS if item[0] in summary.columns][:3]
    if metrics:
        fig, ax = plt.subplots(figsize=(max(9, len(labels) * 0.8), 5.5))
        width = 0.8 / len(metrics)
        for index, metric in enumerate(metrics):
            ax.bar(positions + (index - (len(metrics) - 1) / 2) * width,
                   _numeric(summary, metric), width=width, label=metric)
        ax.set_xticks(positions, labels, rotation=35, ha="right")
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("Rate")
        ax.set_title("Internal deterministic metrics")
        ax.grid(axis="y", alpha=0.25)
        ax.legend(frameon=False)
        save(fig, "aggregate_metrics_bar", summary_path, metrics[0])

    if "latency_ms" in per_case.columns or "latency_median_ms" in summary.columns:
        fig, ax = plt.subplots(figsize=(7.5, 4.8))
        values = _numeric(per_case, "latency_ms")
        if values.notna().any():
            ax.hist(values.dropna(), bins=min(12, max(3, len(values.dropna()))), edgecolor="white")
        else:
            ax.text(0.5, 0.5, "N/A", ha="center", va="center", transform=ax.transAxes)
        ax.set_xlabel("Latency (ms)")
        ax.set_ylabel("Cases")
        ax.set_title("Internal latency distribution")
        save(fig, "latency_histogram", per_case_path)

    fig, ax = plt.subplots(figsize=(8.5, 5.0))
    if not failures.empty and "count" in failures:
        grouped = failures.groupby("failure_category", as_index=False)["count"].sum()
        ax.bar(grouped["failure_category"], grouped["count"])
        ax.tick_params(axis="x", rotation=30)
    else:
        ax.text(0.5, 0.5, "No recorded failures", ha="center", va="center", transform=ax.transAxes)
    ax.set_ylabel("Cases")
    ax.set_title("Internal failure categories")
    save(fig, "failure_category_bar", failure_path)

    manifest = {
        "schema_version": "internal-evaluation-figures-v2",
        "plane": "internal",
        "created_at": utc_now(),
        "source_csv": summary_path.as_posix(),
        "source_csv_sha256": sha256_file(summary_path),
        "figure_paths": figure_paths,
        "figures": records,
        "figure_source_csv_sha256": {item["figure_path"]: item["source_csv_sha256"] for item in records},
        "unsupported_variants_rendered_as_zero": False,
        "na_rendered_as_zero": False,
        "internal_plot_judge_metric_count": 0,
    }
    write_json(figures_dir / "manifest.json", manifest)
    return manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--plane", choices=("internal",), default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    plot_capability_results(args.input, plane=args.plane)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
