"""Write regenerable run artifacts without changing source artifacts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .aggregation import aggregate_results, breakdown
from .io import write_json, write_jsonl
from .reporting import render_run_report


def write_run(
    output_dir: str | Path,
    *,
    manifest: dict[str, Any],
    results: list[dict[str, Any]],
    failures: list[dict[str, Any]],
) -> dict[str, Any]:
    target = Path(output_dir)
    summary = aggregate_results(results)
    write_json(target / "manifest.json", manifest)
    write_jsonl(target / "per_case_results.jsonl", results)
    write_json(target / "metric_summary.json", summary)
    write_json(target / "category_breakdown.json", breakdown(results, "category"))
    write_json(target / "severity_breakdown.json", breakdown(results, "severity"))
    write_jsonl(target / "judge_failures.jsonl", failures)
    write_json(
        target / "comparison_ready.json",
        {
            "run_id": manifest["run_id"],
            "system_name": summary.get("system_name"),
            "manifest_sha256": manifest.get("input_manifest_sha256"),
            "result_count": len(results),
        },
    )
    (target / "report.md").write_text(
        render_run_report(manifest, summary), encoding="utf-8"
    )
    return summary
