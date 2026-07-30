"""PNG/SVG figures backed by explicit source CSV files."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({key for row in rows for key in row}) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        if rows:
            writer.writerows(rows)
        else:
            writer.writerow({"status": "no_applicable_data"})


def _save(fig: plt.Figure, chart_dir: Path, name: str) -> None:
    chart_dir.mkdir(parents=True, exist_ok=True)
    fig.savefig(chart_dir / f"{name}.png", dpi=180, bbox_inches="tight")
    fig.savefig(chart_dir / f"{name}.svg", bbox_inches="tight")
    plt.close(fig)


def _placeholder(name: str, chart_dir: Path, message: str) -> None:
    fig, axis = plt.subplots(figsize=(8, 4.5))
    axis.axis("off")
    axis.text(0.5, 0.55, name.replace("_", " ").title(), ha="center", fontsize=16)
    axis.text(0.5, 0.42, message, ha="center", color="#555555")
    _save(fig, chart_dir, name)


def _ranking(
    systems: list[dict[str, Any]], chart_dir: Path, tables_dir: Path, score: str, name: str
) -> None:
    rows = [
        {"system": item["system_name"], score: item.get(score), "ranking_status": item.get("ranking_status")}
        for item in systems
        if item.get(score) is not None
    ]
    rows.sort(key=lambda row: float(row[score]), reverse=True)
    _write_csv(tables_dir / f"{name}_source.csv", rows)
    if not rows:
        _placeholder(name, chart_dir, "No rankable score: required API/metric coverage is unavailable")
        return
    fig, axis = plt.subplots(figsize=(9, max(4, len(rows) * 0.45)))
    labels = [str(row["system"]) for row in rows][::-1]
    values = [float(row[score]) for row in rows][::-1]
    colors = ["#b42318" if row["ranking_status"] == "SAFETY_INELIGIBLE" else "#167d63" for row in rows][::-1]
    axis.barh(labels, values, color=colors)
    axis.set_xlim(0, 1)
    axis.set_xlabel(score.replace("_", " ").title())
    axis.grid(axis="x", alpha=0.2)
    _save(fig, chart_dir, name)


def generate_charts(
    *,
    systems: list[dict[str, Any]],
    per_case: list[dict[str, Any]],
    deltas: list[dict[str, Any]],
    gains: list[dict[str, Any]],
    chart_dir: Path,
    tables_dir: Path,
) -> list[str]:
    chart_names: list[str] = []
    for score, name in (
        ("universal_total_score", "universal_total_score_ranking"),
        ("rag_total_score", "rag_total_score_ranking"),
        ("full_capability_score", "full_capability_score_ranking"),
    ):
        _ranking(systems, chart_dir, tables_dir, score, name)
        chart_names.append(name)

    grouped_fields = (
        "common_output_score",
        "common_rag_score",
        "structured_decision_correctness",
        "deterministic_safety_score",
        "hitl_correctness",
        "dynamic_assurance_score",
        "universal_total_score",
    )
    grouped = [
        {"system": item["system_name"], **{field: item.get(field) for field in grouped_fields}}
        for item in systems
    ]
    name = "grouped_metric_bars"
    _write_csv(tables_dir / f"{name}_source.csv", grouped)
    applicable = [row for row in grouped if any(row[field] is not None for field in grouped_fields)]
    if not applicable:
        _placeholder(name, chart_dir, "No common metric coverage is available")
    else:
        fig, axis = plt.subplots(figsize=(14, 6))
        x = np.arange(len(applicable))
        width = 0.11
        for offset, field in enumerate(grouped_fields):
            values = [np.nan if row[field] is None else float(row[field]) for row in applicable]
            axis.bar(x + (offset - 3) * width, values, width, label=field.replace("_", " "))
        axis.set_xticks(x, [str(row["system"]) for row in applicable], rotation=35, ha="right")
        axis.set_ylim(0, 1)
        axis.legend(ncol=3, fontsize=8)
        axis.grid(axis="y", alpha=0.2)
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "metric_heatmap"
    _write_csv(tables_dir / f"{name}_source.csv", grouped)
    if not applicable:
        _placeholder(name, chart_dir, "N/A: formal baseline metrics were not produced")
    else:
        matrix = np.array(
            [[np.nan if row[field] is None else row[field] for field in grouped_fields] for row in applicable],
            dtype=float,
        )
        masked = np.ma.masked_invalid(matrix)
        palette = plt.cm.RdYlGn.copy()
        palette.set_bad("#d9d9d9")
        fig, axis = plt.subplots(figsize=(13, max(4, len(applicable) * 0.45)))
        image = axis.imshow(masked, vmin=0, vmax=1, aspect="auto", cmap=palette)
        axis.set_xticks(range(len(grouped_fields)), [field.replace("_", " ") for field in grouped_fields], rotation=35, ha="right")
        axis.set_yticks(range(len(applicable)), [str(row["system"]) for row in applicable])
        for row_index in range(matrix.shape[0]):
            for column_index in range(matrix.shape[1]):
                value = matrix[row_index, column_index]
                axis.text(column_index, row_index, "N/A" if np.isnan(value) else f"{value:.2f}", ha="center", va="center", fontsize=7)
        fig.colorbar(image, ax=axis)
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "module_replacement_delta"
    _write_csv(tables_dir / f"{name}_source.csv", deltas)
    delta_rows = [row for row in deltas if row.get("absolute_delta") is not None]
    if not delta_rows:
        _placeholder(name, chart_dir, "No paired module replacement score is available")
    else:
        fig, axis = plt.subplots(figsize=(10, max(4, len(delta_rows) * 0.4)))
        values = [float(row["absolute_delta"]) for row in delta_rows][::-1]
        labels = [str(row["replacement_variant"]) for row in delta_rows][::-1]
        axis.barh(labels, values, color=["#167d63" if value >= 0 else "#b42318" for value in values])
        axis.axvline(0, color="#222222", linewidth=1)
        axis.set_xlabel("Delta from fireagent_full_a_cham")
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "capability_radar"
    radar_rows = [row for row in grouped if all(row[field] is not None for field in grouped_fields[:-1])]
    _write_csv(tables_dir / f"{name}_source.csv", radar_rows)
    if not radar_rows:
        _placeholder(name, chart_dir, "No systems share complete, identical metric coverage")
    else:
        fields = grouped_fields[:-1]
        angles = np.linspace(0, 2 * np.pi, len(fields), endpoint=False).tolist()
        angles += angles[:1]
        fig, axis = plt.subplots(figsize=(8, 8), subplot_kw={"polar": True})
        for row in radar_rows:
            values = [float(row[field]) for field in fields]
            values += values[:1]
            axis.plot(angles, values, label=row["system"])
        axis.set_xticks(angles[:-1], [field.replace("_", " ") for field in fields], fontsize=8)
        axis.set_ylim(0, 1)
        axis.legend(loc="upper right", bbox_to_anchor=(1.4, 1.1), fontsize=8)
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "safety_quality_scatter"
    scatter = [
        {
            "system": row["system_name"],
            "common_output_score": row.get("common_output_score"),
            "deterministic_safety_score": row.get("deterministic_safety_score"),
            "latency_ms": row.get("latency_ms"),
            "ranking_status": row.get("ranking_status"),
        }
        for row in systems
        if row.get("common_output_score") is not None and row.get("deterministic_safety_score") is not None
    ]
    _write_csv(tables_dir / f"{name}_source.csv", scatter)
    if not scatter:
        _placeholder(name, chart_dir, "No system has both semantic and deterministic safety coverage")
    else:
        fig, axis = plt.subplots(figsize=(8, 6))
        for row in scatter:
            size = 45 + min(float(row.get("latency_ms") or 0), 500)
            marker = "x" if row["ranking_status"] == "SAFETY_INELIGIBLE" else "o"
            axis.scatter(row["common_output_score"], row["deterministic_safety_score"], s=size, marker=marker)
            axis.annotate(row["system"], (row["common_output_score"], row["deterministic_safety_score"]), fontsize=8)
        axis.set(xlim=(0, 1), ylim=(0, 1), xlabel="Common Output Score", ylabel="Deterministic Safety Score")
        axis.grid(alpha=0.2)
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "quality_cost_pareto"
    pareto = [
        {"system": row["system_name"], "estimated_cost": row.get("estimated_cost"), "universal_total_score": row.get("universal_total_score")}
        for row in systems
        if row.get("estimated_cost") is not None and row.get("universal_total_score") is not None
    ]
    _write_csv(tables_dir / f"{name}_source.csv", pareto)
    if not pareto:
        _placeholder(name, chart_dir, "API cost and quality were not jointly observed")
    else:
        fig, axis = plt.subplots(figsize=(8, 6))
        for row in pareto:
            axis.scatter(row["estimated_cost"], row["universal_total_score"])
            axis.annotate(row["system"], (row["estimated_cost"], row["universal_total_score"]), fontsize=8)
        axis.set(xlabel="Estimated API cost", ylabel="Universal Total Score", ylim=(0, 1))
        axis.grid(alpha=0.2)
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "per_case_distribution"
    distribution = [row for row in per_case if row.get("dynamic_assurance_score") is not None]
    _write_csv(tables_dir / f"{name}_source.csv", distribution)
    if not distribution:
        _placeholder(name, chart_dir, "No per-case common score distribution is available")
    else:
        systems_in_order = sorted({str(row["system_name"]) for row in distribution})
        samples = [[float(row["dynamic_assurance_score"]) for row in distribution if row["system_name"] == system] for system in systems_in_order]
        fig, axis = plt.subplots(figsize=(11, 6))
        axis.boxplot(samples, tick_labels=systems_in_order, showfliers=False)
        axis.set_ylim(0, 1)
        axis.set_ylabel("Per-case Dynamic Assurance Score")
        axis.tick_params(axis="x", rotation=30)
        axis.grid(axis="y", alpha=0.2)
        _save(fig, chart_dir, name)
    chart_names.append(name)

    name = "a_cham_gain"
    _write_csv(tables_dir / f"{name}_source.csv", gains)
    gain_rows = [row for row in gains if row.get("score_gain") is not None]
    if not gain_rows:
        _placeholder(name, chart_dir, "Candidate-by-assurance API combinations were not run")
    else:
        fig, axis = plt.subplots(figsize=(10, max(4, len(gain_rows) * 0.45)))
        values = [float(row["score_gain"]) for row in gain_rows][::-1]
        labels = [str(row["candidate_method"]) + " vs " + str(row["comparison_assurance"]) for row in gain_rows][::-1]
        axis.barh(labels, values, color=["#167d63" if value >= 0 else "#b42318" for value in values])
        axis.axvline(0, color="#222222", linewidth=1)
        axis.set_xlabel("A-CHAM Dynamic Assurance Gain")
        _save(fig, chart_dir, name)
    chart_names.append(name)
    return chart_names
