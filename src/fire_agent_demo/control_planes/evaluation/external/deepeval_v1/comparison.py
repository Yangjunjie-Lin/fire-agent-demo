"""Fairness-gated cross-system comparison and leaderboard generation."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

from .aggregation import aggregate_results
from .constants import COMPARISON_SCHEMA_VERSION, PROTOCOL
from .io import read_json, read_jsonl, sha256_json, write_json, write_jsonl
from .reporting import render_leaderboard
from .schema_validation import ExternalEvaluationContractValidator


COMPATIBILITY_FIELDS = (
    "dataset_sha256",
    "case_ids",
    "judge_adapter",
    "judge_provider_id",
    "judge_model",
    "effective_config_sha256",
    "deepeval_version",
    "metric_set",
    "rubric_sha256",
    "thresholds",
    "retrieval_top_k",
    "repetitions",
    "aggregation",
    "execution_class",
)


def compatibility_errors(manifests: list[dict[str, Any]]) -> list[str]:
    if len(manifests) < 2:
        return ["at_least_two_runs_required"]
    baseline = manifests[0]
    errors: list[str] = []
    for index, manifest in enumerate(manifests[1:], 2):
        for field in COMPATIBILITY_FIELDS:
            left = baseline.get(field)
            right = manifest.get(field)
            if field == "case_ids":
                left = sorted(left or [])
                right = sorted(right or [])
            if sha256_json(left) != sha256_json(right):
                errors.append(f"run_{index}:{field}_mismatch")
    for index, manifest in enumerate(manifests, 1):
        if manifest.get("execution_class") == "formal" and manifest.get("formal_run_valid") is not True:
            errors.append(f"run_{index}:formal_run_invalid")
    return errors


def _system_row(summary: dict[str, Any], manifest: dict[str, Any]) -> dict[str, Any]:
    output = (summary.get("scores") or {}).get("common_output_score") or {}
    rag = (summary.get("scores") or {}).get("common_rag_score") or {}
    metrics = summary.get("metrics") or {}
    applicable = int(output.get("applicable_case_count") or 0)
    total = int(output.get("total_case_count") or 0)
    eligibility_counts = summary.get("eligibility_counts") or {}
    if eligibility_counts.get("ineligible", 0):
        eligibility_status = "ineligible"
    elif eligibility_counts.get("not_assessed", 0):
        eligibility_status = "not_assessed"
    else:
        eligibility_status = "eligible"
    return {
        "system_name": summary.get("system_name"),
        "comparison_level": (manifest.get("comparison_levels") or ["output_only"])[0],
        "common_output_score": output.get("mean"),
        "common_output_ci": output.get("bootstrap_95_ci"),
        "common_rag_score": rag.get("mean"),
        "metrics": metrics,
        "safety_gate_pass_rate": summary.get("safety_gate_pass_rate"),
        "overall_eligible": summary.get("overall_eligible"),
        "eligibility_status": eligibility_status,
        "coverage": applicable / total if total else 0.0,
        "applicable_count": applicable,
    }


def build_comparison(
    run_dirs: list[str | Path], output_dir: str | Path
) -> dict[str, Any]:
    paths = [Path(path) for path in run_dirs]
    manifests = [read_json(path / "manifest.json") for path in paths]
    result_sets = [read_jsonl(path / "per_case_results.jsonl") for path in paths]
    validator = ExternalEvaluationContractValidator()
    for manifest, results in zip(manifests, result_sets):
        validator.validate_run_manifest(manifest)
        validator.validate_per_case_results(results)
    errors = compatibility_errors(manifests)
    valid = not errors
    system_rows = [
        _system_row(aggregate_results(results), manifest)
        for results, manifest in zip(result_sets, manifests)
    ]
    if valid:
        system_rows.sort(
            key=lambda row: (
                row.get("common_output_score") is not None,
                row.get("common_output_score") or -1,
            ),
            reverse=True,
        )
    by_case = [
        {str(row["case_id"]): row for row in results} for results in result_sets
    ]
    shared_ids = sorted(set.intersection(*(set(items) for items in by_case))) if by_case else []
    per_case: list[dict[str, Any]] = []
    for case_id in shared_ids:
        per_case.append(
            {
                "case_id": case_id,
                "systems": {
                    str(manifest["system_names"][0]): {
                        "common_output_score": rows[case_id].get("scores", {}).get("common_output_score"),
                        "common_rag_score": rows[case_id].get("scores", {}).get("common_rag_score"),
                        "overall_eligible": rows[case_id].get("overall_eligible"),
                        "eligibility_status": rows[case_id].get("eligibility_status"),
                    }
                    for manifest, rows in zip(manifests, by_case)
                },
            }
        )
    comparison_id = Path(output_dir).name
    execution_class = str(manifests[0].get("execution_class"))
    publication_eligible = bool(
        valid
        and execution_class == "formal"
        and all(manifest.get("formal_run_valid") is True for manifest in manifests)
    )
    comparison_manifest = {
        "schema_version": COMPARISON_SCHEMA_VERSION,
        "protocol": PROTOCOL,
        "comparison_id": comparison_id,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z"),
        "comparison_valid": valid,
        "compatibility_errors": errors,
        "run_ids": [manifest.get("run_id") for manifest in manifests],
        "judge_model": manifests[0].get("judge_model") if manifests else None,
        "dataset_sha256": manifests[0].get("dataset_sha256") if manifests else None,
        "execution_class": execution_class,
        "publication_eligible": publication_eligible,
    }
    summary = {
        "schema_version": COMPARISON_SCHEMA_VERSION,
        "comparison_valid": valid,
        "compatibility_errors": errors,
        "publication_eligible": publication_eligible,
        "execution_class": execution_class,
        "systems": system_rows,
        "common_leaderboard": [row["system_name"] for row in system_rows] if valid else [],
        "rag_leaderboard": (
            [row["system_name"] for row in system_rows if row.get("common_rag_score") is not None]
            if valid
            else []
        ),
    }
    target = Path(output_dir)
    validator.validate_comparison_manifest(comparison_manifest)
    validator.validate_comparison_systems(system_rows)
    validator.validate_per_case_comparison(per_case)
    validator.validate_comparison_report(summary)
    write_json(target / "manifest.json", comparison_manifest)
    write_json(target / "systems.json", system_rows)
    write_jsonl(target / "per_case_comparison.jsonl", per_case)
    write_json(target / "summary.json", summary)
    if valid:
        leaderboard = render_leaderboard(system_rows, comparison_manifest)
    else:
        leaderboard = (
            "# DeepEval External Leaderboard\n\nComparison is invalid and no ranking was produced.\n\n"
            + "\n".join(f"- `{error}`" for error in errors)
            + "\n"
        )
    (target / "leaderboard.md").write_text(leaderboard, encoding="utf-8")
    (target / "report.md").write_text(
        "# Cross-system Comparison\n\n"
        f"- Valid: `{str(valid).lower()}`\n"
        f"- Systems: {', '.join(str(row['system_name']) for row in system_rows)}\n"
        "- Common ranking uses Common Output Score only.\n"
        "- RAG ranking includes only systems with real retrieval context.\n"
        "- N/A is never converted to zero.\n",
        encoding="utf-8",
    )
    return summary
