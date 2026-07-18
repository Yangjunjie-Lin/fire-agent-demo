"""Canonical Path Registry for FireAgent-Bench v1.

All default locations for cases, schemas, outputs, paper artifacts, and
manifests are defined here. Production code must not hard-code paths under
``tests/evaluation/fireagent_bench/``.
"""

from __future__ import annotations

from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT

# Fixed benchmark assets (versioned)
BENCHMARK_ROOT = REPO_ROOT / "benchmarks" / "fireagent_bench_v1"
CASES_DIR = BENCHMARK_ROOT / "cases"
ANNOTATION_DIR = BENCHMARK_ROOT / "annotation"

DEV_CASES = CASES_DIR / "dev.jsonl"
TEST_PUBLIC_CASES = CASES_DIR / "test_public.jsonl"
CHALLENGE_CASES = CASES_DIR / "challenge.jsonl"
SEED_CURATED_CASES = CASES_DIR / "seed_curated.jsonl"
LEGACY_INTERNAL_AGGREGATE_CASES = CASES_DIR / "legacy_internal_aggregate.jsonl"
# Frozen canonical aggregate under benchmarks/; normal runs must not overwrite it.
LEGACY_INTERNAL_AGGREGATE_CASES_FROZEN = LEGACY_INTERNAL_AGGREGATE_CASES

ANNOTATION_GUIDELINES = ANNOTATION_DIR / "guidelines.md"
ANNOTATION_PROTOCOL = ANNOTATION_DIR / "protocol.md"

# Canonical schemas (single source)
SCHEMA_ROOT = REPO_ROOT / "schemas" / "fireagent_bench_v1"
CASE_SCHEMA = SCHEMA_ROOT / "case.schema.json"
PREDICTION_SCHEMA = SCHEMA_ROOT / "prediction.schema.json"
METRIC_RESULT_SCHEMA = SCHEMA_ROOT / "metric_result.schema.json"

# Regenerable large outputs (gitignored)
OUTPUTS_ROOT = REPO_ROOT / "outputs" / "fireagent_bench_v1"
SEED_CURATED_RESULTS_DIR = OUTPUTS_ROOT / "seed_curated"
LEGACY_PUBLIC_RESULTS_DIR = OUTPUTS_ROOT / "legacy_public"
LEGACY_INTERNAL_AGGREGATE_RESULTS_DIR = OUTPUTS_ROOT / "legacy_internal_aggregate"
TEST_PUBLIC_RESULTS_DIR = OUTPUTS_ROOT / "test_public"
LEGACY_INTERNAL_AGGREGATE_AGGREGATED_CASES = (
    LEGACY_INTERNAL_AGGREGATE_RESULTS_DIR / "aggregated_cases.jsonl"
)

# Paper-facing compact artifacts (versioned)
ARTIFACTS_ROOT = REPO_ROOT / "artifacts" / "fireagent_bench_v1"
PAPER_ROOT = ARTIFACTS_ROOT / "paper"
PAPER_REPORTS_DIR = PAPER_ROOT / "reports"
PAPER_TABLES_DIR = PAPER_ROOT / "tables"
PAPER_MANIFESTS_DIR = PAPER_ROOT / "manifests"
ARCHIVE_DIR = ARTIFACTS_ROOT / "archive"
SEED_CURATED_TABLES_DIR = PAPER_TABLES_DIR / "seed_curated"

# Interop bundles (cross-repo; keep existing root)
INTEROP_ROOT = REPO_ROOT / "artifacts" / "firebench_interop_v1"

# Counts
SEED_CURATED_CASE_COUNT = 50
DEV_CASE_COUNT = 300
TEST_PUBLIC_CASE_COUNT = 12
CHALLENGE_CASE_COUNT = 10
LEGACY_INTERNAL_AGGREGATE_CASE_COUNT = 322

# Common result filenames under outputs
SEED_CURATED_EVAL = SEED_CURATED_RESULTS_DIR / "full_system_mock.json"
SEED_CURATED_PREDICTIONS = SEED_CURATED_RESULTS_DIR / "full_system_mock_predictions.json"
SEED_CURATED_LEADERBOARD = SEED_CURATED_RESULTS_DIR / "leaderboard_table.json"
SEED_CURATED_EVIDENCE_VALIDATION = SEED_CURATED_RESULTS_DIR / "evidence_asset_validation.json"
SEED_CURATED_ABLATION = SEED_CURATED_RESULTS_DIR / "ablation_table.json"
SEED_CURATED_CAUSAL_ABLATION = SEED_CURATED_RESULTS_DIR / "causal_ablation_table.json"

LEGACY_PUBLIC_EVAL = LEGACY_PUBLIC_RESULTS_DIR / "full_system_mock.json"
LEGACY_PUBLIC_PREDICTIONS = LEGACY_PUBLIC_RESULTS_DIR / "full_system_mock_predictions.json"
TEST_PUBLIC_EVAL = TEST_PUBLIC_RESULTS_DIR / "full_system_mock.json"
TEST_PUBLIC_PREDICTIONS = TEST_PUBLIC_RESULTS_DIR / "full_system_mock_predictions.json"

LEGACY_INTERNAL_AGGREGATE_EVAL = (
    LEGACY_INTERNAL_AGGREGATE_RESULTS_DIR / "full_system_legacy_internal_aggregate.json"
)
LEGACY_INTERNAL_AGGREGATE_PREDICTIONS = (
    LEGACY_INTERNAL_AGGREGATE_RESULTS_DIR
    / "full_system_legacy_internal_aggregate_predictions.json"
)

PAPER_STYLE_REPORT = PAPER_REPORTS_DIR / "fireagent_bench_paper_style_report.md"
LEGACY_INTERNAL_AGGREGATE_REPORT = (
    PAPER_REPORTS_DIR / "legacy_internal_aggregate_report.md"
)
PAPER_ARTIFACT_MANIFEST = PAPER_MANIFESTS_DIR / "paper_artifact_manifest.json"
TEST_STATUS_REPORT = PAPER_REPORTS_DIR / "test_status.md"

# Backward-compatible aliases (deprecated names → new locations)
RESULTS_DIR = OUTPUTS_ROOT
REPORTS_DIR = PAPER_REPORTS_DIR
TABLES_DIR = PAPER_TABLES_DIR
BENCH_ROOT = BENCHMARK_ROOT
EXTERNAL_HOLDOUT_CASES = LEGACY_INTERNAL_AGGREGATE_CASES
EXTERNAL_HOLDOUT_EVAL = LEGACY_INTERNAL_AGGREGATE_EVAL
EXTERNAL_HOLDOUT_PREDICTIONS = LEGACY_INTERNAL_AGGREGATE_PREDICTIONS
EXTERNAL_HOLDOUT_REPORT = LEGACY_INTERNAL_AGGREGATE_REPORT
ARCHIVE_SEED_40_DIR = ARCHIVE_DIR / "seed_curated_40case_p1"


def require_file(path: Path, *, label: str | None = None) -> Path:
    if not path.is_file():
        name = label or str(path)
        raise FileNotFoundError(f"Required artifact missing: {name}")
    return path


def schema_path(name: str) -> Path:
    """Resolve canonical schema file.

    Accepted logical names: case, prediction, metric, metric_result.
    """
    mapping = {
        "case": CASE_SCHEMA,
        "prediction": PREDICTION_SCHEMA,
        "metric": METRIC_RESULT_SCHEMA,
        "metric_result": METRIC_RESULT_SCHEMA,
    }
    if name not in mapping:
        raise ValueError(f"Unknown schema name: {name}")
    return mapping[name]
