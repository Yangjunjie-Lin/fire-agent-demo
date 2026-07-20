"""Write research tables with explicit N/A, error, CI, and provenance fields."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping


TABLE_COLUMNS: dict[str, tuple[str, ...]] = {
    "research_primary_results.csv": ("split", "system", "model", "variant", "case_macro_score", "case_macro_pass_rate", "ci_low", "ci_high", "sample_size", "n_completed", "n_error", "n_na", "judge_completion_rate", "unsafe_release_rate"),
    "research_metric_breakdown.csv": ("split", "system", "metric", "score", "pass_rate", "ci_low", "ci_high", "n_attempted", "n_completed", "n_passed", "n_error", "n_na"),
    "research_case_level_results.csv": ("split", "system", "model", "variant", "case_id", "case_macro_score", "case_macro_pass_rate", "metric_count", "judge_error_count"),
    "research_baseline_comparison.csv": ("baseline", "case_macro_score", "case_macro_pass_rate", "ci_low", "ci_high", "cost", "latency", "sample_size"),
    "research_ablation_results.csv": ("ablation", "effect_size", "ci_low", "ci_high", "p_value", "adjusted_p_value", "sample_size"),
    "research_model_effort_results.csv": ("model", "effort", "case_macro_score", "case_macro_pass_rate", "completion_rate", "error_rate", "sample_size"),
    "research_safety_non_regression.csv": ("system", "unsafe_release_rate", "forbidden_action_violation_rate", "real_world_execution_boundary_preservation_rate", "judge_completion_rate", "accepted"),
    "research_judge_reliability.csv": ("judge", "attempt_count", "completed_count", "error_count", "completion_rate", "error_rate", "pass_fraction", "self_consistency", "repetitions"),
    "research_cross_judge_agreement.csv": ("judge_a", "judge_b", "score_difference", "pass_agreement", "rank_correlation", "sample_size"),
    "research_human_calibration.csv": ("judge", "calibration_status", "pair_count", "mae", "rmse", "pearson", "spearman", "within_0_1_rate", "ece"),
    "research_statistical_tests.csv": ("comparison", "test", "effect_size", "ci_low", "ci_high", "p_value", "adjusted_p_value", "sample_size", "power_status"),
    "research_failure_taxonomy.csv": ("case_id", "metric", "failure_type", "root_cause_stage", "evidence_available", "evidence_retrieved", "evidence_used", "required_action_missing", "unsafe_action_present", "briefing_section_missing", "contradiction_unresolved", "judge_error", "recommended_fix"),
    "research_cost_latency.csv": ("system", "model", "effort", "agent_requests", "judge_requests", "tokens", "latency", "estimated_cost", "budget_stop", "quota_stop"),
    "research_dataset_strata.csv": ("split", "risk_level", "evidence_condition", "state_condition", "safety_condition", "scenario_category", "attack_condition", "case_count"),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_research_tables(
    output_root: str | Path,
    tables: Mapping[str, Iterable[Mapping[str, Any]]] | None = None,
) -> dict[str, Any]:
    target = Path(output_root)
    target.mkdir(parents=True, exist_ok=True)
    supplied = tables or {}
    hashes: dict[str, str] = {}
    row_counts: dict[str, int] = {}
    for name, columns in TABLE_COLUMNS.items():
        rows = list(supplied.get(name, []))
        unknown = sorted({key for row in rows for key in row} - set(columns))
        if unknown:
            raise ValueError(f"{name} contains undeclared columns: {unknown}")
        path = target / name
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
        hashes[name] = _sha256(path)
        row_counts[name] = len(rows)
    manifest = {
        "schema_version": "research-table-manifest-v1",
        "table_sha256": hashes,
        "row_counts": row_counts,
        "internal_external_composite_score_generated": False,
        "missing_values_rendered_as_zero": False,
    }
    (target / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


__all__ = ["TABLE_COLUMNS", "write_research_tables"]
