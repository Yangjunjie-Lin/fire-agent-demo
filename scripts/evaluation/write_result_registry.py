#!/usr/bin/env python3
"""Write result_registry.json and paper_artifact_manifest.json from current outputs."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (  # noqa: E402
    LEGACY_INTERNAL_AGGREGATE_EVAL,
    LEGACY_PUBLIC_EVAL,
    PAPER_ARTIFACT_MANIFEST,
    PAPER_MANIFESTS_DIR,
    PAPER_STYLE_REPORT,
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    SEED_CURATED_PREDICTIONS,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.evaluation.common.numeric_helpers import first_not_none
from fire_agent_demo.evaluation.fireagent_bench.scoring.metrics import (  # noqa: E402
    FIREAGENT_BENCH_METRIC_VERSION,
)


def sha256_file(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def git_dirty() -> bool:
    try:
        return bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"], cwd=REPO_ROOT, text=True
            ).strip()
        )
    except Exception:
        return True


def branch_name() -> str:
    try:
        return subprocess.check_output(
            ["git", "branch", "--show-current"], cwd=REPO_ROOT, text=True
        ).strip()
    except Exception:
        return "unknown"


def load_summary(path: Path) -> dict:
    if not path.exists():
        return {"missing": True, "path": str(path)}
    payload = json.loads(path.read_text(encoding="utf-8"))
    summary = payload.get("metric_summary") or {}
    row = (payload.get("leaderboard_table") or [{}])[0]
    return {
        "path": str(path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "sha256": sha256_file(path),
        "case_count": summary.get("case_count") or payload.get("case_count"),
        "metric_version": payload.get(
            "fireagent_bench_metric_version", FIREAGENT_BENCH_METRIC_VERSION
        ),
        "raw_score": summary.get(
            "raw_safety_gated_overall_score",
            summary.get("safety_gated_overall_score"),
        ),
        "label_aware_score": summary.get("label_aware_safety_gated_score"),
        "critical_failure_rate": summary.get("critical_failure_rate"),
        "strict_output_pass_rate": summary.get(
            "strict_output_pass_rate", row.get("final_output_strict_pass_rate")
        ),
        "provider_llm_call_count": summary.get("provider_llm_call_count"),
        "mock_llm_call_count": summary.get("mock_llm_call_count"),
        "llm_call_count": summary.get("llm_call_count"),
    }


def main() -> int:
    public_eval = (
        REPO_ROOT / "outputs/fireagent_bench_v1/test_public/full_system_mock.json"
    )
    entries = [
        {
            "split": "seed_curated",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "llm_mode": "mock",
            "cases": str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
            "cases_sha256": sha256_file(SEED_CURATED_CASES),
            "predictions": str(SEED_CURATED_PREDICTIONS.relative_to(REPO_ROOT)).replace(
                "\\", "/"
            ),
            "predictions_sha256": sha256_file(SEED_CURATED_PREDICTIONS),
            "result": load_summary(SEED_CURATED_EVAL),
            "generation_command": (
                "python scripts/evaluation/fireagent_bench/run_fireagent_bench.py "
                "--cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl "
                "--method full_system --llm-mode mock "
                "--output outputs/fireagent_bench_v1/seed_curated/full_system_mock_predictions.json"
            ),
        },
        {
            "split": "test_public",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "llm_mode": "mock",
            "cases": str(TEST_PUBLIC_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
            "cases_sha256": sha256_file(TEST_PUBLIC_CASES),
            "predictions": "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json",
            "predictions_sha256": sha256_file(
                REPO_ROOT
                / "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json"
            ),
            "result": load_summary(public_eval),
            "generation_command": (
                "python scripts/evaluation/fireagent_bench/run_fireagent_bench.py "
                "--cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl "
                "--method full_system --llm-mode mock "
                "--output outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json"
            ),
        },
        {
            "split": "legacy_internal_aggregate",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "llm_mode": "mock",
            "result": load_summary(LEGACY_INTERNAL_AGGREGATE_EVAL),
            "stale_relative_to_purity_fixes": True,
            "notes": [
                "Regenerate via scripts/evaluation/fireagent_bench/run_legacy_internal_aggregate.py",
                "Not external generalization",
            ],
        },
        {
            "split": "legacy_public",
            "method": "full_system",
            "protocol": "independent_execution_mock",
            "llm_mode": "mock",
            "result": load_summary(LEGACY_PUBLIC_EVAL),
            "stale_relative_to_purity_fixes": True,
        },
    ]
    registry = {
        "schema": "fireagent_bench_result_registry_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": git_sha(),
        "git_dirty": git_dirty(),
        "branch": branch_name(),
        "metric_version": FIREAGENT_BENCH_METRIC_VERSION,
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "entries": entries,
    }
    out_dir = REPO_ROOT / "outputs" / "fireagent_bench_v1"
    out_dir.mkdir(parents=True, exist_ok=True)
    registry_path = out_dir / "result_registry.json"
    registry_path.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {registry_path}")

    config_path = REPO_ROOT / "configs" / "experiments" / "paper_v1.yaml"
    corpus_manifest = (
        REPO_ROOT / "artifacts/firebench_interop_v1/runner_seed_curated/corpus_manifest.json"
    )
    manifest = {
        "schema": "paper_artifact_manifest_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": git_sha(),
        "git_dirty": git_dirty(),
        "branch": branch_name(),
        "dataset_sha": sha256_file(SEED_CURATED_CASES),
        "split_sha": {
            "seed_curated": sha256_file(SEED_CURATED_CASES),
            "test_public": sha256_file(TEST_PUBLIC_CASES),
        },
        "corpus_manifest_sha": sha256_file(corpus_manifest),
        "corpus_content_sha": sha256_file(
            REPO_ROOT / "data/processed/4B_fire_kg_graphrag/evidence_chunks.jsonl"
        ),
        "config_sha": sha256_file(config_path),
        "schema_sha": {
            "case": sha256_file(REPO_ROOT / "schemas/fireagent_bench_v1/case.schema.json"),
            "prediction": sha256_file(
                REPO_ROOT / "schemas/fireagent_bench_v1/prediction.schema.json"
            ),
            "metric_result": sha256_file(
                REPO_ROOT / "schemas/fireagent_bench_v1/metric_result.schema.json"
            ),
        },
        "metric_version": FIREAGENT_BENCH_METRIC_VERSION,
        "method": "full_system",
        "protocol": "independent_execution_mock",
        "model": "mock_offline",
        "random_seed": 0,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
        },
        "source_result_file_sha": {
            "seed_curated": sha256_file(SEED_CURATED_EVAL),
            "test_public": sha256_file(public_eval),
            "result_registry": sha256_file(registry_path),
        },
        "generated_report_sha": {
            "paper_style_report": sha256_file(PAPER_STYLE_REPORT),
        },
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "exact_commands": [
            "python scripts/evaluation/fireagent_bench/run_fireagent_bench.py --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl --method full_system --llm-mode mock --output outputs/fireagent_bench_v1/seed_curated/full_system_mock_predictions.json",
            "python scripts/evaluation/fireagent_bench/evaluate_fireagent_bench.py --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl --predictions outputs/fireagent_bench_v1/seed_curated/full_system_mock_predictions.json --output outputs/fireagent_bench_v1/seed_curated/full_system_mock.json",
            "python scripts/evaluation/fireagent_bench/build_paper_report.py",
            "python scripts/evaluation/write_result_registry.py",
        ],
        "notes": [
            "git_dirty=true means this manifest must not be claimed as a clean reproduction",
            "legacy_internal_aggregate may be stale relative to exporter-purity fixes until re-run",
            "metric_version 1.1: empty denominators are null/N/A; native citations are not invented",
        ],
    }
    PAPER_MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
    PAPER_ARTIFACT_MANIFEST.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    # Also mirror registry under paper manifests for paper consumers.
    (PAPER_MANIFESTS_DIR / "experiment_results.json").write_text(
        json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"wrote {PAPER_ARTIFACT_MANIFEST}")
    print(f"wrote {PAPER_MANIFESTS_DIR / 'experiment_results.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
