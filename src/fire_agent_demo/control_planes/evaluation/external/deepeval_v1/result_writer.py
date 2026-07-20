"""Write regenerable run artifacts without changing source artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .aggregation import aggregate_results, breakdown
from .io import sha256_json, write_json, write_jsonl
from .reporting import render_run_report
from .schema_validation import ExternalEvaluationContractValidator


def write_run(
    output_dir: str | Path,
    *,
    manifest: dict[str, Any],
    results: list[dict[str, Any]],
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    target = Path(output_dir)
    summary = aggregate_results(results)
    category_breakdown = breakdown(results, "category")
    severity_breakdown = breakdown(results, "severity")
    comparison_ready = {
        "run_id": manifest["run_id"],
        "system_name": summary.get("system_name"),
        "manifest_sha256": sha256_json(manifest),
        "result_count": len(results),
    }
    validator = ExternalEvaluationContractValidator()
    validator.validate_run_manifest(manifest)
    validator.validate_per_case_results(results)
    validator.validate_metric_summary(summary)
    validator.validate_breakdown(category_breakdown)
    validator.validate_breakdown(severity_breakdown)
    validator.validate_comparison_ready(comparison_ready)
    write_json(target / "manifest.json", manifest)
    write_jsonl(target / "per_case_results.jsonl", results)
    write_json(target / "metric_summary.json", summary)
    write_json(target / "category_breakdown.json", category_breakdown)
    write_json(target / "severity_breakdown.json", severity_breakdown)
    write_jsonl(target / "judge_failures.jsonl", failures)
    write_json(target / "comparison_ready.json", comparison_ready)
    (target / "report.md").write_text(
        render_run_report(manifest, summary), encoding="utf-8"
    )
    return summary
