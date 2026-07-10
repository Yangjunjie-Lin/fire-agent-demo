"""Canonical FireAgent-Bench v1 artifact paths for reporting and consistency tests."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
BENCH_ROOT = REPO_ROOT / "tests/evaluation/fireagent_bench"
CASES_DIR = BENCH_ROOT / "cases"
RESULTS_DIR = BENCH_ROOT / "results"
REPORTS_DIR = BENCH_ROOT / "reports"
TABLES_DIR = REPORTS_DIR / "tables"

SEED_CURATED_CASE_COUNT = 50
SEED_CURATED_CASES = CASES_DIR / "fireagent_bench_seed_curated.jsonl"
SEED_CURATED_RESULTS_DIR = RESULTS_DIR / "seed_curated"
SEED_CURATED_TABLES_DIR = TABLES_DIR / "seed_curated"

LEGACY_PUBLIC_EVAL = RESULTS_DIR / "full_system_mock.json"
LEGACY_PUBLIC_PREDICTIONS = RESULTS_DIR / "full_system_mock_predictions.json"

SEED_CURATED_EVAL = SEED_CURATED_RESULTS_DIR / "full_system_mock.json"
SEED_CURATED_PREDICTIONS = SEED_CURATED_RESULTS_DIR / "full_system_mock_predictions.json"
SEED_CURATED_LEADERBOARD = SEED_CURATED_RESULTS_DIR / "leaderboard_table.json"
SEED_CURATED_EVIDENCE_VALIDATION = SEED_CURATED_RESULTS_DIR / "evidence_asset_validation.json"
SEED_CURATED_ABLATION = SEED_CURATED_RESULTS_DIR / "ablation_table.json"
SEED_CURATED_CAUSAL_ABLATION = SEED_CURATED_RESULTS_DIR / "causal_ablation_table.json"

EXTERNAL_HOLDOUT_EVAL = RESULTS_DIR / "full_system_external_holdout.json"
EXTERNAL_HOLDOUT_PREDICTIONS = RESULTS_DIR / "full_system_external_holdout_predictions.json"
EXTERNAL_HOLDOUT_CASES = CASES_DIR / "fireagent_bench_external_holdout.jsonl"

PAPER_STYLE_REPORT = REPORTS_DIR / "fireagent_bench_paper_style_report.md"
EXTERNAL_HOLDOUT_REPORT = REPORTS_DIR / "external_holdout_report.md"

ARCHIVE_SEED_40_DIR = RESULTS_DIR / "archive" / "seed_curated_40case_p1"


def require_file(path: Path, *, label: str | None = None) -> Path:
    if not path.is_file():
        name = label or str(path)
        raise FileNotFoundError(f"Required artifact missing: {name}")
    return path
