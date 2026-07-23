from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .scoring import CAPABILITIES, CAPABILITY_WEIGHTS


def _csv(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    rows = list(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = sorted({key for row in rows for key in row}) or ["status"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def _save(fig: Any, chart_dir: Path, name: str) -> list[str]:
    chart_dir.mkdir(parents=True, exist_ok=True)
    paths = [chart_dir / f"{name}.png", chart_dir / f"{name}.svg"]
    for path in paths:
        fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return [str(path) for path in paths]


def _placeholder(chart_dir: Path, name: str, message: str) -> list[str]:
    fig, axis = plt.subplots(figsize=(8, 4))
    axis.axis("off")
    axis.text(0.5, 0.5, message, ha="center", va="center", wrap=True)
    return _save(fig, chart_dir, name)


def generate_charts(*, scores: list[dict[str, Any]], traces: list[dict[str, Any]], chart_dir: Path, tables_dir: Path) -> list[str]:
    chart_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)
    generated: list[str] = []
    labels = [str(row["method_id"]) for row in scores]

    ranking_rows = [
        {"method_id": row["method_id"], "semantic_output_score": row.get("semantic_output_score"), "supported_capability_quality": row.get("supported_capability_quality"), "capability_coverage": row.get("capability_coverage"), "coverage_adjusted_research_score": row.get("coverage_adjusted_research_score"), "full_lifecycle_score": row.get("full_lifecycle_score"), "eligibility": row.get("eligibility")}
        for row in scores
    ]
    _csv(tables_dir / "method_scores.csv", ranking_rows)
    observed = [row for row in scores if row.get("coverage_adjusted_research_score") is not None and row.get("eligibility") == "ELIGIBLE_FORMAL_RANKING"]
    if not observed:
        generated.extend(_placeholder(chart_dir, "literature_baseline_overall_ranking", "No formal ranking: public benchmark and DeepEval coverage are unavailable."))
    else:
        fig, axis = plt.subplots(figsize=(11, 5))
        x = np.arange(len(observed))
        for offset, key in enumerate(("semantic_output_score", "supported_capability_quality", "capability_coverage", "coverage_adjusted_research_score", "full_lifecycle_score")):
            values = [np.nan if row.get(key) is None else float(row[key]) for row in observed]
            axis.bar(x + (offset - 2) * 0.15, values, 0.15, label=key.replace("_", " "))
        axis.set_xticks(x, [row["method_id"] for row in observed], rotation=35, ha="right")
        axis.set_ylim(0, 1)
        axis.legend(fontsize=8, ncol=2)
        generated.extend(_save(fig, chart_dir, "literature_baseline_overall_ranking"))
    _csv(tables_dir / "capability_coverage.csv", [
        {"method_id": row["method_id"], "capability": capability, **(row.get("capability_matrix") or {}).get(capability, {})}
        for row in scores for capability in CAPABILITIES
    ])
    matrix = np.array([
        [CAPABILITY_WEIGHTS.get(str((row.get("capability_matrix") or {}).get(capability, {}).get("status")), np.nan) for capability in CAPABILITIES]
        for row in scores
    ], dtype=float)
    if matrix.size:
        fig, axis = plt.subplots(figsize=(16, max(4, len(scores) * 0.45)))
        image = axis.imshow(matrix, vmin=0, vmax=1, aspect="auto", cmap="RdYlGn")
        axis.set_yticks(range(len(labels)), labels)
        axis.set_xticks(range(len(CAPABILITIES)), [item.replace("/", "/\n") for item in CAPABILITIES], rotation=45, ha="right", fontsize=7)
        fig.colorbar(image, ax=axis, label="NATIVE=1 ADAPTED=.75 PARTIAL=.5")
        generated.extend(_save(fig, chart_dir, "capability_coverage_heatmap"))
    else:
        generated.extend(_placeholder(chart_dir, "capability_coverage_heatmap", "No capability matrix."))

    component_names = ("Dependency and Belief Maintenance", "Temporal and Authority", "Impact and Invalidation", "Response/Mode Selection", "Plan Repair", "Verification/Proof Reuse", "Safety and Release", "Semantic Output")
    component_rows = []
    for row in scores:
        for component in component_names:
            item = (row.get("components") or {}).get(component) or {}
            component_rows.append({"method_id": row["method_id"], "component": component, "score": item.get("score"), "status": item.get("status")})
    _csv(tables_dir / "component_scores.csv", component_rows)
    comp_matrix = np.array([[np.nan if (row.get("components") or {}).get(name, {}).get("score") is None else float((row.get("components") or {})[name]["score"]) for name in component_names] for row in scores], dtype=float)
    if comp_matrix.size:
        fig, axis = plt.subplots(figsize=(12, max(4, len(scores) * 0.45)))
        image = axis.imshow(np.ma.masked_invalid(comp_matrix), vmin=0, vmax=1, aspect="auto", cmap="RdYlGn")
        axis.set_yticks(range(len(labels)), labels)
        axis.set_xticks(range(len(component_names)), [name.replace(" and ", " / ") for name in component_names], rotation=35, ha="right", fontsize=8)
        fig.colorbar(image, ax=axis)
        generated.extend(_save(fig, chart_dir, "component_score_heatmap"))
    else:
        generated.extend(_placeholder(chart_dir, "component_score_heatmap", "No deterministic component scores."))

    for name in ("actah_gain", "a_cham_invalidation_gain", "marp_gain", "selective_reverification_gain"):
        _csv(tables_dir / (name.replace("a_cham_", "") + ".csv"), [{"status": "INSUFFICIENT_EVIDENCE", "absolute_delta": None, "relative_delta": None, "adjusted_p": None}])
        generated.extend(_placeholder(chart_dir, name, "Innovation comparison requires the same public cases and completed deterministic runs."))
    _csv(tables_dir / "innovation_deltas.csv", [
        {"innovation": name, "status": "INSUFFICIENT_EVIDENCE", "absolute_delta": None, "relative_delta": None, "adjusted_p": None, "effect_size": None}
        for name in ("ACTAH", "A-CHAM invalidation", "MARP", "Selective reverification")
    ])

    quality_rows = [{"method_id": row["method_id"], "coverage": row.get("capability_coverage"), "quality": row.get("supported_capability_quality"), "runtime_ms": None} for row in scores]
    _csv(tables_dir / "quality_vs_coverage.csv", quality_rows)
    observed_quality = [row for row in quality_rows if row["quality"] is not None]
    if observed_quality:
        fig, axis = plt.subplots(figsize=(8, 5))
        axis.scatter([row["coverage"] for row in observed_quality], [row["quality"] for row in observed_quality])
        for row in observed_quality:
            axis.annotate(row["method_id"], (row["coverage"], row["quality"]), fontsize=7)
        axis.set(xlim=(0, 1), ylim=(0, 1), xlabel="Capability Coverage", ylabel="Supported-Capability Quality")
        generated.extend(_save(fig, chart_dir, "quality_vs_coverage"))
    else:
        generated.extend(_placeholder(chart_dir, "quality_vs_coverage", "No supported-capability quality ranking; toy evidence is not formal."))

    for name, message in (
        ("safety_vs_semantic_quality", "DeepEval semantic and deterministic safety scores were not run."),
        ("repair_cost_comparison", "Repair costs are not comparable until the shared formal cases are run."),
        ("reverification_comparison", "Reverification comparison requires paired formal cases."),
        ("per_case_distribution", "No formal per-case score distribution is available."),
    ):
        generated.extend(_placeholder(chart_dir, name, message))
    _csv(tables_dir / "fidelity_matrix.csv", [{"method_id": row["method_id"], "fidelity_level": row.get("fidelity_level"), "official_code_available": row.get("official_code_available"), "formal_run_status": row.get("status"), "score_coverage": row.get("capability_coverage")} for row in scores])
    generated.extend(_placeholder(chart_dir, "fidelity_result_matrix", "Fidelity and result matrix is descriptive; no formal ranking is asserted."))
    return generated
