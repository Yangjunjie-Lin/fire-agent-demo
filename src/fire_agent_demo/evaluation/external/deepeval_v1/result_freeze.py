"""Explicitly freeze compact external-evaluation artifacts after quality gates."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from .io import read_json, write_json


def freeze_run(
    run_dir: str | Path,
    artifact_root: str | Path,
    *,
    max_judge_error_rate: float = 0.01,
) -> dict[str, Any]:
    source = Path(run_dir)
    manifest = read_json(source / "manifest.json")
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
        "frozen_files": [
            manifest_target.as_posix(),
            report_target.as_posix(),
            table_target.as_posix(),
        ],
    }
    write_json(target / "manifests" / f"{manifest['run_id']}.freeze_receipt.json", receipt)
    return receipt
