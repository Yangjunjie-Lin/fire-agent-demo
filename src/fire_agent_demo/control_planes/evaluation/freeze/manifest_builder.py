"""Draft and final freeze manifest construction."""

from __future__ import annotations

import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import first_not_none
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_REPORTS_DIR,
    REPO_ROOT,
    SEED_CURATED_CASES,
    SEED_CURATED_RESULTS_DIR,
)
from fire_agent_demo.control_planes.evaluation.freeze.checksum_validator import sha256_file
from fire_agent_demo.control_planes.evaluation.freeze.preflight import (
    changed_paths,
    git_sha,
    unexpected_changes,
)


def build_manifest(
    config: dict[str, Any],
    config_path: Path,
    *,
    clean_at_start: bool,
    dirty_before: list[str],
    dirty_after: list[str],
    pytest_result: dict[str, Any] | None,
    repo_root: Path = REPO_ROOT,
) -> dict[str, Any]:
    case_path = repo_root / str(
        config.get(
            "seed_cases",
            str(SEED_CURATED_CASES.relative_to(repo_root)).replace("\\", "/"),
        )
    )
    branch = "unknown"
    try:
        branch = subprocess.check_output(
            ["git", "branch", "--show-current"],
            cwd=repo_root,
            text=True,
        ).strip()
    except Exception:
        pass
    seed_eval = SEED_CURATED_RESULTS_DIR / "full_system_mock.json"
    changed_after = changed_paths(dirty_after)
    unexpected = unexpected_changes(changed_after)
    return {
        "schema": "paper_artifact_manifest_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": git_sha(repo_root=repo_root),
        "branch": branch,
        "source_tree_clean_at_start": clean_at_start,
        "source_commit_sha": git_sha(repo_root=repo_root),
        "dirty_paths_before_run": changed_paths(dirty_before),
        "changed_paths_after_run": changed_after,
        "unexpected_changed_paths": unexpected,
        "git_dirty": bool(dirty_after),
        "dataset_sha": sha256_file(case_path),
        "split_sha": {
            "seed_curated": sha256_file(SEED_CURATED_CASES),
            "test_public": sha256_file(
                repo_root / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"
            ),
        },
        "config_sha": sha256_file(config_path),
        "schema_sha": {
            "case": sha256_file(repo_root / "schemas/fireagent_bench_v1/case.schema.json"),
            "prediction": sha256_file(
                repo_root / "schemas/fireagent_bench_v1/prediction.schema.json"
            ),
            "metric_result": sha256_file(
                repo_root / "schemas/fireagent_bench_v1/metric_result.schema.json"
            ),
            "interop_prediction": sha256_file(
                repo_root / "schemas/firebench_interop_v1/prediction_schema.json"
            ),
        },
        "corpus_sha": sha256_file(
            repo_root / "data/processed/4B_fire_kg_graphrag/evidence_chunks.jsonl"
        ),
        "source_result_sha": sha256_file(seed_eval),
        "model": config.get("model", "mock_offline"),
        "method": config.get("method", "full_system"),
        "protocol": "independent_execution_mock",
        "metric_version": "1.1",
        "random_seed": config.get("random_seed", 0),
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "schema_version": "firebench-interop-v1",
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "pytest": pytest_result,
        "artifact_validation_status": None,
        "publish_status": "not_started",
        "freeze_status": "pending",
        "freeze_completion_status": "pending",
        "interop_runner_leakage_scan_passed": None,
        "deterministic_regeneration_passed": None,
        "all_checksums_valid": None,
        "all_reports_synced": None,
        "exact_commands": [
            "python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml"
        ],
        "notes": [
            "mock results are engineering-only and must not enter final paper leaderboards",
            "seed_curated is synthetic/template-based/single-curator",
            "legacy_internal_aggregate is an internal aggregate; not external generalization",
            "formal reproduction requires source_tree_clean_at_start=true and empty unexpected_changed_paths",
            "resource_track default for interop smoke is closed_book",
        ],
    }


def write_summary_from_registry(*, repo_root: Path = REPO_ROOT) -> None:
    """Refresh summary metrics table from machine-readable evaluation JSONs."""
    summary_path = PAPER_REPORTS_DIR / "fireagent_bench_summary.md"
    public = repo_root / "outputs/fireagent_bench_v1/test_public/full_system_mock.json"
    seed = SEED_CURATED_RESULTS_DIR / "full_system_mock.json"
    if not public.is_file() or not seed.is_file() or not summary_path.is_file():
        return

    def _row(path: Path) -> dict[str, Any]:
        payload = json.loads(path.read_text(encoding="utf-8"))
        summary = payload.get("metric_summary") or {}
        return {
            "cases": payload.get("case_count") or summary.get("case_count"),
            "raw": summary.get("raw_safety_gated_overall_score"),
            "label_aware": summary.get("label_aware_safety_gated_score"),
            "cfr": summary.get("critical_failure_rate"),
            "routing": first_not_none(
                summary.get("routing_decision_f1"), summary.get("scenario_tool_f1")
            ),
            "evidence": first_not_none(
                summary.get("evidence_support_rate"), summary.get("citation_support_rate")
            ),
            "blocked": summary.get("blocked_action_recall"),
            "hitl": summary.get("hitl_recall"),
            "strict": summary.get("strict_output_pass_rate"),
        }

    public_row = _row(public)
    seed_row = _row(seed)

    def fmt(value: Any) -> str:
        if isinstance(value, (int, float)):
            return f"{float(value):.4f}"
        return "N/A"

    block = f"""## Reproducible mock runs (machine-generated)

Canonical numbers come from evaluation JSON under `outputs/fireagent_bench_v1/`.
Do not hand-edit these tables.

### test_public (full_system mock)

| Cases | Raw Safety-Gated Overall | Label-Aware Safety-Gated Overall | Critical Failure Rate | Routing F1 | Evidence Score | Blocked Recall | HITL Recall | Final Strict |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| {public_row['cases']} | {fmt(public_row['raw'])} | {fmt(public_row['label_aware'])} | {fmt(public_row['cfr'])} | {fmt(public_row['routing'])} | {fmt(public_row['evidence'])} | {fmt(public_row['blocked'])} | {fmt(public_row['hitl'])} | {fmt(public_row['strict'])} |

### seed_curated (full_system mock)

| Cases | Raw Safety-Gated Overall | Label-Aware Safety-Gated Overall | Critical Failure Rate | Final Strict | Provider LLM Calls |
|---:|---:|---:|---:|---:|---:|
| {seed_row['cases']} | {fmt(seed_row['raw'])} | {fmt(seed_row['label_aware'])} | {fmt(seed_row['cfr'])} | {fmt(seed_row['strict'])} | 0.0000 |

These results measure offline mock behavior. Sparse legacy labels must not be
interpreted as expert-adjudicated whole-system accuracy.
"""
    text = summary_path.read_text(encoding="utf-8")
    marker = "## Reproducible public mock run"
    alt = "## Reproducible mock runs (machine-generated)"
    if alt in text:
        prefix = text.split(alt, 1)[0]
        summary_path.write_text(prefix + block, encoding="utf-8")
    elif marker in text:
        prefix = text.split(marker, 1)[0]
        summary_path.write_text(prefix + block, encoding="utf-8")
    else:
        summary_path.write_text(text.rstrip() + "\n\n" + block, encoding="utf-8")
