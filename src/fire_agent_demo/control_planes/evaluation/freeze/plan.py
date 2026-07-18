"""Build freeze pipeline step plans and allowed generated-path prefixes."""

from __future__ import annotations

import sys
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_REPORTS_DIR,
    REPO_ROOT,
    SEED_CURATED_CASES,
    SEED_CURATED_RESULTS_DIR,
    SEED_CURATED_TABLES_DIR,
)

# Paths that may change during a formal reproduction (generated artifacts only).
ALLOWED_GENERATED_PATH_PREFIXES = (
    "outputs/",
    "artifacts/fireagent_bench_v1/paper/",
    "artifacts/fireagent_bench_v1/archive/",
    "artifacts/firebench_interop_v1/",
)

FORBIDDEN_SOURCE_PREFIXES = (
    "src/",
    "scripts/",
    "tests/",
    "schemas/",
    "benchmarks/",
    "configs/",
    "docs/",
    "data/",
    "README.md",
    "README.zh-CN.md",
    "requirements.txt",
)

# Relative paths compared across dual staging runs (stable core artifacts).
DETERMINISTIC_COMPARE_PATHS = [
    "artifacts/firebench_interop_v1/runner_seed_curated/input_cases.jsonl",
    "artifacts/firebench_interop_v1/runner_seed_curated/manifest.json",
    "artifacts/firebench_interop_v1/evaluator_seed_curated/gold_labels.jsonl",
    "artifacts/firebench_interop_v1/evaluator_seed_curated/case_id_map.jsonl",
    "artifacts/firebench_interop_v1/evaluator_seed_curated/manifest.json",
    "outputs/fireagent_bench_v1/seed_curated/full_system_mock.json",
    "outputs/fireagent_bench_v1/test_public/full_system_mock.json",
]


def with_path_roots(cmd: list[str], staging_root: Path | None) -> list[str]:
    """Append --output-root/--artifact-root when running under a staging tree."""
    if staging_root is None:
        return cmd
    return cmd + [
        "--output-root",
        str(staging_root / "outputs"),
        "--artifact-root",
        str(staging_root / "artifacts"),
    ]


def build_pipeline_steps(
    *,
    staging_root: Path | None,
    skip_heavy: bool,
    model_id: str,
    include_pytest: bool,
    junit_path: Path | None,
) -> tuple[list[list[str]], Path, Path, Path]:
    """Build artifact-generation commands for one staging (or formal) root.

    Returns (steps, interop_runner, interop_eval, awaiting_path).
    """
    use_staging = staging_root is not None
    results_dir = (
        staging_root / "outputs/fireagent_bench_v1/seed_curated"
        if use_staging
        else SEED_CURATED_RESULTS_DIR
    )
    reports_dir = (
        staging_root / "artifacts/fireagent_bench_v1/paper/tables/seed_curated"
        if use_staging
        else SEED_CURATED_TABLES_DIR
    )
    results_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    cases = str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/")
    public_cases = "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"
    py = sys.executable
    env_prefix = [py]

    public_pred = (
        str(staging_root / "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json")
        if use_staging
        else "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json"
    )
    public_eval = (
        str(staging_root / "outputs/fireagent_bench_v1/test_public/full_system_mock.json")
        if use_staging
        else "outputs/fireagent_bench_v1/test_public/full_system_mock.json"
    )
    seed_pred = str(Path(results_dir) / "full_system_mock_predictions.json")
    seed_eval = str(Path(results_dir) / "full_system_mock.json")
    interop_runner = (
        str(staging_root / "artifacts/firebench_interop_v1/runner_seed_curated")
        if use_staging
        else "artifacts/firebench_interop_v1/runner_seed_curated"
    )
    interop_eval = (
        str(staging_root / "artifacts/firebench_interop_v1/evaluator_seed_curated")
        if use_staging
        else "artifacts/firebench_interop_v1/evaluator_seed_curated"
    )
    smoke_root = (
        str(staging_root / "outputs/interop/test_public/smoke")
        if use_staging
        else "outputs/interop/test_public/smoke"
    )
    paper_report = (
        staging_root / "artifacts/fireagent_bench_v1/paper/reports/fireagent_bench_paper_style_report.md"
        if use_staging
        else PAPER_REPORTS_DIR / "fireagent_bench_paper_style_report.md"
    )
    registry_out = (
        staging_root / "outputs/fireagent_bench_v1/result_registry.json"
        if use_staging
        else REPO_ROOT / "outputs/fireagent_bench_v1/result_registry.json"
    )
    audit_out = (
        staging_root / "outputs/fireagent_bench_v1/dataset_audits/seed_curated.json"
        if use_staging
        else REPO_ROOT / "outputs/fireagent_bench_v1/dataset_audits/seed_curated.json"
    )
    awaiting_path = (
        staging_root / "outputs/interop/test_public/formal/awaiting_real_model_predictions.json"
        if use_staging
        else REPO_ROOT / "outputs/interop/test_public/formal/awaiting_real_model_predictions.json"
    )
    module_tracks = (
        staging_root / "artifacts/fireagent_bench_v1/paper/reports/module_tracks"
        if use_staging
        else PAPER_REPORTS_DIR / "module_tracks"
    )

    steps: list[list[str]] = []
    if not skip_heavy:
        steps.extend(
            [
                env_prefix
                + [
                    "scripts/evaluation/fireagent_bench/compare_methods.py",
                    "--cases",
                    cases,
                    "--agent-brain-mode",
                    "llm_mock",
                    "--output-dir",
                    str(results_dir),
                    "--reports-dir",
                    str(reports_dir),
                    "--save-predictions",
                ],
                env_prefix
                + [
                    "scripts/evaluation/fireagent_bench/run_fireagent_bench.py",
                    "--cases",
                    public_cases,
                    "--method",
                    "full_system",
                    "--agent-brain-mode",
                    "llm_mock",
                    "--output",
                    public_pred,
                ],
                env_prefix
                + [
                    "scripts/evaluation/fireagent_bench/evaluate_fireagent_bench.py",
                    "--cases",
                    public_cases,
                    "--predictions",
                    public_pred,
                    "--output",
                    public_eval,
                ],
                env_prefix
                + [
                    "scripts/evaluation/fireagent_bench/run_legacy_internal_aggregate.py",
                ],
            ]
        )

    steps.extend(
        [
            env_prefix
            + [
                "scripts/evaluation/fireagent_bench/validate_evidence_assets.py",
                "--predictions",
                seed_pred,
                "--output",
                str(Path(results_dir) / "evidence_asset_validation.json"),
            ],
            env_prefix
            + [
                "scripts/evaluation/fireagent_bench/build_supplemental_tables.py",
                "--reports-dir",
                str(reports_dir),
                "--predictions",
                seed_pred,
                "--evaluation",
                seed_eval,
            ],
            env_prefix
            + [
                "scripts/evaluation/fireagent_bench/build_paper_report.py",
                "--public-eval",
                public_eval,
                "--seed-eval",
                seed_eval,
                "--seed-predictions",
                seed_pred,
                "--seed-evidence-validation",
                str(Path(results_dir) / "evidence_asset_validation.json"),
                "--output",
                str(paper_report),
            ],
            env_prefix
            + [
                "scripts/evaluation/module_tracks/build_module_track_reports.py",
                "--seed-results-dir",
                str(results_dir),
                "--track-reports-dir",
                str(module_tracks),
            ],
            env_prefix
            + [
                "scripts/evaluation/fireagent_bench/audit_dataset_quality.py",
                "--cases",
                cases,
                "--split-name",
                "seed_curated",
                "--other-splits",
                f"test_public:{public_cases}",
                "--output",
                str(audit_out),
            ],
            env_prefix
            + [
                "scripts/evaluation/write_result_registry.py",
                "--output",
                str(registry_out),
            ],
            env_prefix
            + [
                "scripts/evaluation/interop/export_runner_bundle.py",
                "--cases",
                cases,
                "--output-dir",
                interop_runner,
                "--evaluator-output-dir",
                interop_eval,
                "--resource-track",
                "closed_book",
            ],
            env_prefix
            + [
                "scripts/evaluation/interop/export_runner_bundle.py",
                "--cases",
                public_cases,
                "--output-dir",
                f"{smoke_root}/runner",
                "--evaluator-output-dir",
                f"{smoke_root}/evaluator",
                "--resource-track",
                "closed_book",
            ],
            # Offline reproduction: smoke only. mock_offline never enters formal/.
            env_prefix
            + [
                "scripts/evaluation/interop/reproduce_controlled_comparison.py",
                "--split",
                "test_public",
                "--mode",
                "smoke",
                "--method-id",
                "fireagent_full",
                "--model-id",
                model_id if "mock" in model_id else "mock_offline",
                "--native-predictions",
                public_pred,
            ],
        ]
    )

    # Redirect formal outputs/artifacts into staging when roots are set.
    steps = [with_path_roots(cmd, staging_root) for cmd in steps]

    if include_pytest and junit_path is not None:
        steps.append(
            env_prefix
            + [
                "-m",
                "pytest",
                "tests/evaluation/fireagent_bench",
                "tests/evaluation/interop",
                "tests/evaluation/module_tracks",
                "tests/modules/brain_router",
                "tests/integration",
                "tests/test_run_scenario.py",
                "tests/test_project_scope.py",
                "tests/test_repository_structure.py",
                "tests/test_documentation_links.py",
                "-q",
                f"--junitxml={junit_path}",
            ]
        )

    return steps, Path(interop_runner), Path(interop_eval), awaiting_path
