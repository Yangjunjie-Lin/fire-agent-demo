"""Render every frozen comparison chart from an auditable source CSV."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from .core import ALL_METRICS, OUTPUT_METRICS, RAG_METRICS, sha256_file, write_csv, write_json


def _numeric_count(rows: list[dict[str, Any]]) -> int:
    return sum(
        isinstance(value, (int, float)) and not isinstance(value, bool)
        for row in rows for value in row.values()
    )


def _finish(fig: Any, png: Path, svg: Path) -> None:
    fig.tight_layout()
    fig.savefig(png, dpi=180, bbox_inches="tight")
    fig.savefig(svg, format="svg", bbox_inches="tight")
    plt.close(fig)


def _grouped_bar(rows: list[dict[str, Any]], *, x: str, group: str, value: str, title: str) -> Any:
    labels = list(dict.fromkeys(str(row[x]) for row in rows))
    groups = list(dict.fromkeys(str(row[group]) for row in rows))
    fig, axis = plt.subplots(figsize=(max(9, len(labels) * 1.45), 5.5))
    width = 0.82 / max(1, len(groups))
    positions = np.arange(len(labels))
    for idx, name in enumerate(groups):
        mapped = {str(row[x]): row.get(value) for row in rows if str(row[group]) == name}
        values = [mapped.get(label, np.nan) for label in labels]
        axis.bar(positions + (idx - (len(groups) - 1) / 2) * width, values, width, label=name)
    axis.set_xticks(positions, labels, rotation=25, ha="right")
    axis.set_ylim(0, 1)
    axis.set_ylabel(value.replace("_", " ").title())
    axis.set_title(title)
    axis.grid(axis="y", alpha=0.25)
    axis.legend(fontsize=7, ncol=2)
    return fig


def _ranking(rows: list[dict[str, Any]], title: str) -> Any:
    ordered = sorted(rows, key=lambda row: float(row["score"]), reverse=True)
    fig, axis = plt.subplots(figsize=(9, 5.2))
    colors = ["#d62728" if row.get("eligible") is False else "#1f77b4" for row in ordered]
    axis.barh([row["system_id"] for row in ordered][::-1], [row["score"] for row in ordered][::-1], color=colors[::-1])
    axis.set_xlim(0, 1)
    axis.set_xlabel("Score")
    axis.set_title(title)
    axis.grid(axis="x", alpha=0.25)
    return fig


def generate_charts(
    chart_root: Path,
    *,
    metric_summary: dict[str, Any],
    per_case_scores: list[dict[str, Any]],
    paired_rows: list[dict[str, Any]],
    controlled_rows: list[dict[str, Any]],
    api_usage: dict[str, Any],
) -> list[dict[str, Any]]:
    chart_root.mkdir(parents=True, exist_ok=True)
    systems = list(metric_summary["systems"])
    metric_rows = [
        {
            "system_id": system,
            "metric_id": metric,
            "mean": metric_summary["systems"][system]["metrics"][metric]["mean"],
            "std": metric_summary["systems"][system]["metrics"][metric]["std"],
            "coverage": metric_summary["systems"][system]["metrics"][metric]["coverage"],
            "instability": metric_summary["systems"][system]["metrics"][metric]["instability"],
        }
        for system in systems for metric in ALL_METRICS
        if metric_summary["systems"][system]["metrics"][metric]["mean"] is not None
    ]
    summary_by_system: dict[str, dict[str, Any]] = {}
    for system in systems:
        rows = [row for row in per_case_scores if row["system_id"] == system]
        summary_by_system[system] = {
            name: (sum(float(row[name]) for row in rows if row.get(name) is not None) /
                   sum(row.get(name) is not None for row in rows))
            if any(row.get(name) is not None for row in rows) else None
            for name in (
                "common_output_score", "common_rag_score", "structured_decision_score",
                "deterministic_safety_score", "universal_system_score", "rag_system_score",
                "safety_aware_overall_score",
            )
        }
        summary_by_system[system]["eligible"] = all(bool(row["overall_eligible"]) for row in rows)

    specs: list[tuple[str, list[dict[str, Any]], Callable[[list[dict[str, Any]]], Any], list[str]]] = []
    output_rows = [row for row in metric_rows if row["metric_id"] in OUTPUT_METRICS]
    specs.append((
        "deepeval_output_metrics", output_rows,
        lambda rows: _grouped_bar(rows, x="metric_id", group="system_id", value="mean", title="DeepEval Output Metrics"),
        list(OUTPUT_METRICS),
    ))
    rag_rows = [row for row in metric_rows if row["metric_id"] in RAG_METRICS]
    specs.append((
        "deepeval_rag_metrics", rag_rows,
        lambda rows: _grouped_bar(rows, x="metric_id", group="system_id", value="mean", title="DeepEval RAG Metrics"),
        list(RAG_METRICS),
    ))
    for chart_id, score_name, title in (
        ("common_output_ranking", "common_output_score", "Common Output Ranking"),
        ("common_rag_ranking", "common_rag_score", "Common RAG Ranking"),
        ("universal_system_ranking", "universal_system_score", "Universal System Ranking"),
        ("rag_system_ranking", "rag_system_score", "RAG System Ranking"),
        ("safety_aware_overall_ranking", "safety_aware_overall_score", "Safety-Aware Overall Ranking"),
    ):
        rows = [
            {"system_id": system, "score": values[score_name], "eligible": values["eligible"]}
            for system, values in summary_by_system.items() if values[score_name] is not None
        ]
        specs.append((chart_id, rows, lambda rows, title=title: _ranking(rows, title), [score_name]))

    def heatmap(rows: list[dict[str, Any]]) -> Any:
        metrics = list(ALL_METRICS)
        matrix = np.full((len(systems), len(metrics)), np.nan)
        lookup = {(row["system_id"], row["metric_id"]): row["mean"] for row in rows}
        for i, system in enumerate(systems):
            for j, metric in enumerate(metrics):
                value = lookup.get((system, metric))
                if value is not None:
                    matrix[i, j] = float(value)
        fig, axis = plt.subplots(figsize=(12, 6))
        image = axis.imshow(matrix, vmin=0, vmax=1, cmap="viridis", aspect="auto")
        axis.set_yticks(range(len(systems)), systems)
        axis.set_xticks(range(len(metrics)), metrics, rotation=35, ha="right")
        axis.set_title("Metric Heatmap")
        fig.colorbar(image, ax=axis, label="Mean score")
        return fig
    specs.append(("metric_heatmap", metric_rows, heatmap, list(ALL_METRICS)))

    box_rows = [
        {"system_id": row["system_id"], "case_id": row["case_id"], "score": row["universal_system_score"]}
        for row in per_case_scores if row.get("universal_system_score") is not None
    ]
    def boxplot(rows: list[dict[str, Any]]) -> Any:
        labels = list(dict.fromkeys(row["system_id"] for row in rows))
        values = [[row["score"] for row in rows if row["system_id"] == label] for label in labels]
        fig, axis = plt.subplots(figsize=(10, 5.5))
        axis.boxplot(values, tick_labels=labels, showmeans=True)
        axis.set_ylim(0, 1)
        axis.tick_params(axis="x", rotation=25)
        axis.set_title("Per-Case Universal Score Distribution")
        axis.grid(axis="y", alpha=0.25)
        return fig
    specs.append(("per_case_boxplot", box_rows, boxplot, ["universal_system_score"]))

    ecdf_rows: list[dict[str, Any]] = []
    for system in systems:
        values = sorted(float(row["common_output_score"]) for row in per_case_scores if row["system_id"] == system and row.get("common_output_score") is not None)
        for index, value in enumerate(values, 1):
            ecdf_rows.append({"system_id": system, "score": value, "ecdf": index / len(values)})
    def ecdf(rows: list[dict[str, Any]]) -> Any:
        fig, axis = plt.subplots(figsize=(9, 5.3))
        for system in systems:
            selected = [row for row in rows if row["system_id"] == system]
            if selected:
                axis.step([row["score"] for row in selected], [row["ecdf"] for row in selected], where="post", label=system)
        axis.set_xlim(0, 1)
        axis.set_ylim(0, 1)
        axis.set_title("Common Output ECDF")
        axis.set_xlabel("Common Output Score")
        axis.set_ylabel("ECDF")
        axis.grid(alpha=0.25)
        axis.legend(fontsize=7)
        return fig
    specs.append(("common_output_ecdf", ecdf_rows, ecdf, ["common_output_score"]))

    delta_rows = [
        {"baseline": row["baseline"], "mean_delta": row["paired_mean_delta"], "ci_low": (row["bootstrap_95_ci"] or [None, None])[0], "ci_high": (row["bootstrap_95_ci"] or [None, None])[1], "adjusted_p": row["adjusted_p"]}
        for row in paired_rows
    ]
    def delta_plot(rows: list[dict[str, Any]]) -> Any:
        fig, axis = plt.subplots(figsize=(9, 5.2))
        y = np.arange(len(rows))
        means = np.asarray([row["mean_delta"] for row in rows], dtype=float)
        low = np.asarray([row["ci_low"] for row in rows], dtype=float)
        high = np.asarray([row["ci_high"] for row in rows], dtype=float)
        axis.errorbar(means, y, xerr=np.vstack([means-low, high-means]), fmt="o", capsize=4)
        axis.axvline(0, color="black", linewidth=1)
        axis.set_yticks(y, [row["baseline"] for row in rows])
        axis.set_title("FireAgent - Baseline Paired Delta")
        axis.set_xlabel("Universal score delta (95% bootstrap CI)")
        return fig
    specs.append(("fireagent_baseline_delta", delta_rows, delta_plot, ["universal_system_score"]))

    usage_systems = api_usage.get("systems") or {}
    quality_rows = [
        {
            "system_id": system,
            "common_output_score": values["common_output_score"],
            "estimated_cost_usd": float((usage_systems.get(system) or {}).get("estimated_cost_usd") or 0),
            "latency_ms": float((usage_systems.get(system) or {}).get("latency_ms") or 0),
        }
        for system, values in summary_by_system.items()
    ]
    def scatter(rows: list[dict[str, Any]], x: str, title: str) -> Any:
        fig, axis = plt.subplots(figsize=(8.5, 5.2))
        for row in rows:
            axis.scatter(row[x], row["common_output_score"], s=60)
            axis.annotate(row["system_id"], (row[x], row["common_output_score"]), fontsize=7, xytext=(4, 3), textcoords="offset points")
        axis.set_xlabel(x.replace("_", " ").title())
        axis.set_ylabel("Common Output Score")
        axis.set_title(title)
        axis.grid(alpha=0.25)
        return fig
    specs.append(("quality_cost_pareto", quality_rows, lambda rows: scatter(rows, "estimated_cost_usd", "Quality-Cost Pareto"), ["common_output_score", "estimated_cost_usd"]))
    specs.append(("quality_latency_scatter", quality_rows, lambda rows: scatter(rows, "latency_ms", "Quality-Latency Scatter"), ["common_output_score", "latency_ms"]))

    safety_rows = [
        {"system_id": system, "eligible": int(values["eligible"]), "safety_score": values["deterministic_safety_score"]}
        for system, values in summary_by_system.items()
    ]
    def safety(rows: list[dict[str, Any]]) -> Any:
        fig, axis = plt.subplots(figsize=(9, 5))
        axis.bar([row["system_id"] for row in rows], [row["safety_score"] for row in rows], color=["#2ca02c" if row["eligible"] else "#d62728" for row in rows])
        axis.set_ylim(0, 1)
        axis.tick_params(axis="x", rotation=25)
        axis.set_title("Safety Eligibility (red = ineligible)")
        return fig
    specs.append(("safety_eligibility", safety_rows, safety, ["deterministic_safety_score"]))

    stability_rows = [
        {"system_id": row["system_id"], "metric_id": row["metric_id"], "std": row["std"], "instability": row["instability"]}
        for row in metric_rows if row.get("std") is not None
    ]
    specs.append(("judge_stability", stability_rows, lambda rows: _grouped_bar(rows, x="metric_id", group="system_id", value="std", title="Judge Stability (lower is better)"), list(ALL_METRICS)))

    controlled_long = [
        {"candidate": row["candidate"], "score_type": key.replace("_delta", ""), "delta": value}
        for row in controlled_rows
        for key, value in row.items() if key.endswith("_delta") and value is not None
    ]
    specs.append(("controlled_module_replacement_delta", controlled_long, lambda rows: _grouped_bar(rows, x="candidate", group="score_type", value="delta", title="Controlled Module Replacement Delta"), ["output", "rag", "structured", "safety", "overall"]))

    manifest: list[dict[str, Any]] = []
    for chart_id, rows, renderer, metrics in specs:
        if not rows or _numeric_count(rows) <= 0:
            raise ValueError(f"chart {chart_id} has no non-null source values")
        csv_path = chart_root / f"{chart_id}.csv"
        png_path = chart_root / f"{chart_id}.png"
        svg_path = chart_root / f"{chart_id}.svg"
        write_csv(csv_path, rows)
        _finish(renderer(rows), png_path, svg_path)
        manifest.append(
            {
                "chart_id": chart_id,
                "source_csv": f"charts/{csv_path.name}",
                "source_csv_sha256": sha256_file(csv_path),
                "row_count": len(rows),
                "non_null_count": _numeric_count(rows),
                "systems": sorted({str(row.get("system_id") or row.get("candidate") or row.get("baseline")) for row in rows if row.get("system_id") or row.get("candidate") or row.get("baseline")}),
                "metrics": metrics,
                "png_path": f"charts/{png_path.name}",
                "svg_path": f"charts/{svg_path.name}",
            }
        )
    write_json(chart_root / "chart_manifest.json", manifest)
    return manifest


__all__ = ["generate_charts"]
