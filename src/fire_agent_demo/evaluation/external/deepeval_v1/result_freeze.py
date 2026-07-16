"""Explicitly freeze compact external-evaluation artifacts after quality gates."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .io import read_json, read_jsonl, write_json
from .schema_validation import ExternalEvaluationContractValidator


def freeze_run(
    run_dir: str | Path,
    artifact_root: str | Path,
    *,
    max_judge_error_rate: float = 0.01,
    allow_development_freeze: bool = False,
) -> dict[str, Any]:
    source = Path(run_dir)
    manifest = read_json(source / "manifest.json")
    summary = read_json(source / "metric_summary.json")
    per_case_results = read_jsonl(source / "per_case_results.jsonl")
    validator = ExternalEvaluationContractValidator()
    validator.validate_run_manifest(manifest)
    validator.validate_metric_summary(summary)
    validator.validate_per_case_results(per_case_results)
    is_formal = manifest.get("execution_class") == "formal"
    if not is_formal and not allow_development_freeze:
        raise ValueError("freeze blocked: development runs require --allow-development-freeze")
    if is_formal:
        formal_gates = {
            "formal_run_valid": manifest.get("formal_run_valid") is True,
            "real_judge": manifest.get("judge_provider") != "mock",
            "worktree_clean": manifest.get("worktree_clean") is True,
            "schema_validation_passed": manifest.get("schema_validation_passed") is True,
            "case_prediction_count_match": manifest.get("case_count") == manifest.get("prediction_count"),
            "dataset_sha256": bool(manifest.get("dataset_sha256")),
            "prediction_artifact_sha256": bool(manifest.get("prediction_artifact_sha256")),
            "input_manifest_sha256": bool(manifest.get("input_manifest_sha256")),
            "effective_config_sha256": bool(manifest.get("effective_config_sha256")),
            "original_config_sha256": bool(manifest.get("original_config_sha256")),
            "judge_config_sha256": bool(manifest.get("judge_config_sha256")),
            "rubric_sha256": bool(manifest.get("rubric_sha256")),
        }
        failed = [name for name, passed in formal_gates.items() if not passed]
        if failed:
            raise ValueError("freeze blocked: formal gates failed: " + ", ".join(failed))
    case_count = int(manifest.get("case_count") or 0)
    metric_count = len(manifest.get("metric_set") or [])
    denominator = max(1, case_count * metric_count * int(manifest.get("repetitions") or 1))
    error_rate = int(manifest.get("judge_error_count") or 0) / denominator
    if error_rate > max_judge_error_rate:
        raise ValueError(
            f"freeze blocked: judge error rate {error_rate:.4f} exceeds {max_judge_error_rate:.4f}"
        )
    target = Path(artifact_root)
    manifest_target = target / "manifests" / f"{manifest['run_id']}.json"
    report_target = target / "reports" / f"{manifest['run_id']}.md"
    table_target = target / "tables" / f"{manifest['run_id']}_metric_summary.json"
    for item in (manifest_target, report_target, table_target):
        item.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source / "manifest.json", manifest_target)
    shutil.copy2(source / "report.md", report_target)
    shutil.copy2(source / "metric_summary.json", table_target)
    receipt = {
        "run_id": manifest["run_id"],
        "judge_error_rate": error_rate,
        "max_judge_error_rate": max_judge_error_rate,
        "formal": is_formal,
        "publication_eligible": bool(is_formal and manifest.get("formal_run_valid")),
        "development_artifact": not is_formal,
        "frozen_files": [
            manifest_target.as_posix(),
            report_target.as_posix(),
            table_target.as_posix(),
        ],
    }
    write_json(target / "manifests" / f"{manifest['run_id']}.freeze_receipt.json", receipt)
    return receipt
