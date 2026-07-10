#!/usr/bin/env python3
"""Single entrypoint for regenerating paper-facing evaluation artifacts.

Offline/mock-safe by default. Does not call paid APIs or real-world execution.

Usage:
  python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
  python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.evaluation.common.numeric_helpers import first_not_none
from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_ARTIFACT_MANIFEST,
    PAPER_MANIFESTS_DIR,
    PAPER_REPORTS_DIR,
    SEED_CURATED_CASES,
    SEED_CURATED_RESULTS_DIR,
    SEED_CURATED_TABLES_DIR,
    TEST_STATUS_REPORT,
)
from fire_agent_demo.evaluation.fireagent_bench.reporting.result_registry import (
    build_result_registry,
    update_summary_file,
    write_result_registry,
)
from fire_agent_demo.evaluation.freeze import (
    compare_deterministic_trees,
    default_publish_map,
    transactional_publish,
    validate_checksums,
    validate_head_consistency,
    validate_mock_formal_isolation,
    validate_report_sync_paths,
    validate_runner_leakage,
    write_publish_status,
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


def _sha256_file(path: Path) -> str | None:
    if not path.exists() or not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_sha() -> str:
    try:
        return (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=REPO_ROOT,
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
        )
    except Exception:
        return "unknown"


def _git_porcelain() -> list[str]:
    try:
        text = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            text=True,
        )
    except Exception:
        return ["<git-status-unavailable>"]
    return [line for line in text.splitlines() if line.strip()]


def _changed_paths(porcelain: list[str]) -> list[str]:
    paths: list[str] = []
    for line in porcelain:
        # formats: " M path", "?? path", "R  a -> b"
        body = line[3:] if len(line) > 3 else line
        if " -> " in body:
            body = body.split(" -> ", 1)[1]
        paths.append(body.replace("\\", "/").strip())
    return paths


def _unexpected_changes(changed: list[str]) -> list[str]:
    unexpected: list[str] = []
    for path in changed:
        if any(path.startswith(prefix) for prefix in ALLOWED_GENERATED_PATH_PREFIXES):
            continue
        unexpected.append(path)
    return unexpected


def assert_same_source_commit(*shas: str | None, expected: str) -> list[str]:
    errors: list[str] = []
    for sha in shas:
        if sha is None:
            continue
        if sha != expected:
            errors.append(f"commit mismatch: {sha} != {expected}")
    return errors


def _behind_main_count() -> int:
    try:
        text = subprocess.check_output(
            ["git", "rev-list", "--left-right", "--count", "main...HEAD"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
        left, _right = text.split()
        return int(left)
    except Exception:
        return 0


def _preflight(config_path: Path) -> list[str]:
    errors: list[str] = []
    required = [
        config_path,
        SEED_CURATED_CASES,
        REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl",
        REPO_ROOT / "schemas/fireagent_bench_v1/case.schema.json",
        REPO_ROOT / "schemas/firebench_interop_v1/prediction_schema.json",
        REPO_ROOT / "schemas/scenario_run_v1/output.schema.json",
        REPO_ROOT / "scripts/run_scenario.py",
    ]
    for path in required:
        if not path.exists():
            errors.append(f"missing required asset: {path}")
    try:
        import pytest  # noqa: F401
        import jsonschema  # noqa: F401
    except ImportError as exc:
        errors.append(f"missing dependency: {exc}")
    if sys.version_info < (3, 10):
        errors.append("python>=3.10 required")
    return errors


def _write_json(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def _flag_from_validator(path: Path, key: str) -> Any:
    """Read a freeze flag from a validator JSON file (never invent True)."""
    if not path.is_file():
        return False
    payload = json.loads(path.read_text(encoding="utf-8"))
    if key not in payload:
        return False
    return payload[key]


def _atomic_publish(
    staging_root: Path,
    mappings: list[tuple[Path, Path]] | None = None,
) -> dict[str, Any]:
    """Transactionally publish validated staging artifacts (rename + backup).

    Never uses ``rmtree(dest) + copytree(src, dest)`` as the primary publish path.
    """
    resolved = mappings if mappings is not None else default_publish_map(REPO_ROOT, staging_root)
    report = transactional_publish(resolved)
    write_publish_status(staging_root / "publish_status.json", report)
    return report


def _load_yaml_or_json(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError:
            payload: dict[str, Any] = {}
            for line in text.splitlines():
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or ":" not in stripped:
                    continue
                key, value = stripped.split(":", 1)
                payload[key.strip()] = value.strip().strip("\"'")
            return payload
        loaded = yaml.safe_load(text) or {}
        return loaded if isinstance(loaded, dict) else {}
    loaded = json.loads(text)
    return loaded if isinstance(loaded, dict) else {}


def _run(cmd: list[str], *, dry_run: bool, env: dict[str, str] | None = None) -> int:
    print("+", " ".join(cmd))
    if dry_run:
        return 0
    completed = subprocess.run(cmd, cwd=REPO_ROOT, env=env)
    return int(completed.returncode)


def _staging_env(staging_root: Path) -> dict[str, str]:
    """Point child scripts at staging roots when they honor FIREAGENT_* env vars."""
    env = os.environ.copy()
    env["FIREAGENT_OUTPUT_ROOT"] = str(staging_root / "outputs")
    env["FIREAGENT_ARTIFACT_ROOT"] = str(staging_root / "artifacts")
    return env


def build_manifest(
    config: dict[str, Any],
    config_path: Path,
    *,
    clean_at_start: bool,
    dirty_before: list[str],
    dirty_after: list[str],
    pytest_result: dict[str, Any] | None,
) -> dict[str, Any]:
    case_path = REPO_ROOT / str(
        config.get(
            "seed_cases",
            str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
        )
    )
    branch = "unknown"
    try:
        branch = subprocess.check_output(
            ["git", "branch", "--show-current"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
    except Exception:
        pass
    seed_eval = SEED_CURATED_RESULTS_DIR / "full_system_mock.json"
    changed_after = _changed_paths(dirty_after)
    unexpected = _unexpected_changes(changed_after)
    return {
        "schema": "paper_artifact_manifest_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": _git_sha(),
        "branch": branch,
        "source_tree_clean_at_start": clean_at_start,
        "source_commit_sha": _git_sha(),
        "dirty_paths_before_run": _changed_paths(dirty_before),
        "changed_paths_after_run": changed_after,
        "unexpected_changed_paths": unexpected,
        "git_dirty": bool(dirty_after),
        "dataset_sha": _sha256_file(case_path),
        "split_sha": {
            "seed_curated": _sha256_file(SEED_CURATED_CASES),
            "test_public": _sha256_file(
                REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"
            ),
        },
        "config_sha": _sha256_file(config_path),
        "schema_sha": {
            "case": _sha256_file(REPO_ROOT / "schemas/fireagent_bench_v1/case.schema.json"),
            "prediction": _sha256_file(
                REPO_ROOT / "schemas/fireagent_bench_v1/prediction.schema.json"
            ),
            "metric_result": _sha256_file(
                REPO_ROOT / "schemas/fireagent_bench_v1/metric_result.schema.json"
            ),
            "interop_prediction": _sha256_file(
                REPO_ROOT / "schemas/firebench_interop_v1/prediction_schema.json"
            ),
        },
        "corpus_sha": _sha256_file(
            REPO_ROOT / "data/processed/4B_fire_kg_graphrag/evidence_chunks.jsonl"
        ),
        "source_result_sha": _sha256_file(seed_eval),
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
        "freeze_status": "pending",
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


def _write_summary_from_registry() -> None:
    """Refresh summary metrics table from machine-readable evaluation JSONs."""
    summary_path = PAPER_REPORTS_DIR / "fireagent_bench_summary.md"
    public = REPO_ROOT / "outputs/fireagent_bench_v1/test_public/full_system_mock.json"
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


def _awaiting_formal_payload() -> dict[str, Any]:
    return {
        "status": "awaiting_real_model_predictions",
        "formal_result": False,
        "rankable": False,
        "unrankable_reason": "mock_or_fixture_result",
        "note": "Offline freeze generates smoke engineering results only; formal awaits real models.",
    }


def _with_path_roots(cmd: list[str], staging_root: Path | None) -> list[str]:
    """Append --output-root/--artifact-root when running under a staging tree."""
    if staging_root is None:
        return cmd
    return cmd + [
        "--output-root",
        str(staging_root / "outputs"),
        "--artifact-root",
        str(staging_root / "artifacts"),
    ]


def _build_pipeline_steps(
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
                    "--llm-mode",
                    "mock",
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
                    "--llm-mode",
                    "mock",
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
    steps = [_with_path_roots(cmd, staging_root) for cmd in steps]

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
                "-q",
                f"--junitxml={junit_path}",
            ]
        )

    return steps, Path(interop_runner), Path(interop_eval), awaiting_path


def _run_pipeline(
    steps: list[list[str]],
    *,
    dry_run: bool,
    env: dict[str, str] | None,
    staging_root: Path | None,
    head_at_start: str,
    clean_at_start: bool,
) -> tuple[int, str | None]:
    """Execute every step; any non-zero return code aborts the pipeline."""
    for cmd in steps:
        code = _run(cmd, dry_run=dry_run, env=env)
        if code != 0:
            failed_step = " ".join(cmd)
            if staging_root is not None:
                fail_log = staging_root / "freeze_failed.json"
                _write_json(
                    fail_log,
                    {
                        "freeze_status": "failed",
                        "failed_step": failed_step,
                        "source_commit_sha": head_at_start,
                        "source_tree_clean_at_start": clean_at_start,
                    },
                )
                print(f"ERROR: freeze failed; staging log at {fail_log}", file=sys.stderr)
            return code, failed_step
    return 0, None


def _run_validators(
    *,
    validator_dir: Path,
    head_at_start: str,
    interop_runner: Path,
    interop_eval: Path,
    interop_root: Path,
    registry_path: Path,
    summary_path: Path,
    paper_path: Path,
    deterministic_report: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    """Run real freeze validators and persist JSON; flags are read back from files."""
    validator_dir.mkdir(parents=True, exist_ok=True)
    head_errors: list[str] = []

    registry: dict[str, Any] = {}
    if registry_path.is_file():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))

    runner_manifest_path = interop_runner / "manifest.json"
    evaluator_manifest_path = interop_eval / "manifest.json"
    observed = {
        "result_registry": registry.get("commit_sha"),
        "runner_manifest": (
            json.loads(runner_manifest_path.read_text(encoding="utf-8")).get("source_commit_sha")
            if runner_manifest_path.is_file()
            else None
        ),
        "evaluator_manifest": (
            json.loads(evaluator_manifest_path.read_text(encoding="utf-8")).get("source_commit_sha")
            if evaluator_manifest_path.is_file()
            else None
        ),
    }
    commit_result = validate_head_consistency(expected=head_at_start, observed=observed)
    commit_path = validator_dir / "commit_validator.json"
    _write_json(commit_path, commit_result)
    head_errors = list(_flag_from_validator(commit_path, "errors") or [])

    leakage = validate_runner_leakage(interop_runner)
    leakage_path = validator_dir / "leakage_validator.json"
    _write_json(leakage_path, leakage)

    mock_formal = validate_mock_formal_isolation(interop_root=interop_root)
    mock_path = validator_dir / "mock_formal_validator.json"
    _write_json(mock_path, mock_formal)

    report_sync = validate_report_sync_paths(
        registry_path=registry_path,
        summary_path=summary_path,
        paper_path=paper_path,
    )
    sync_path = validator_dir / "report_sync_validator.json"
    _write_json(sync_path, report_sync)

    checksum = validate_checksums(
        bundle_dirs=[interop_runner, interop_eval],
        registry=registry if registry else None,
        root=REPO_ROOT,
    )
    checksum_path = validator_dir / "checksum_validator.json"
    _write_json(checksum_path, checksum)

    if deterministic_report is not None:
        det_path = validator_dir / "deterministic_validator.json"
        _write_json(det_path, deterministic_report)

    # Manifest flags MUST come from validator JSON outputs — never hardcoded True.
    flags: dict[str, Any] = {
        "head_consistency_passed": _flag_from_validator(commit_path, "head_consistency_passed"),
        "interop_runner_leakage_scan_passed": _flag_from_validator(
            leakage_path, "interop_runner_leakage_scan_passed"
        ),
        "mock_formal_isolation_passed": _flag_from_validator(
            mock_path, "mock_formal_isolation_passed"
        ),
        "all_reports_synced": _flag_from_validator(sync_path, "all_reports_synced"),
        "all_checksums_valid": _flag_from_validator(checksum_path, "all_checksums_valid"),
        "deterministic_regeneration_passed": (
            None
            if deterministic_report is None
            else _flag_from_validator(
                validator_dir / "deterministic_validator.json",
                "deterministic_regeneration_passed",
            )
        ),
    }
    return flags, head_errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "configs/experiments/paper_v1.yaml",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--allow-paid-llm",
        action="store_true",
        help="Explicit opt-in; this script still does not auto-run paid APIs.",
    )
    parser.add_argument("--skip-pytest", action="store_true")
    parser.add_argument(
        "--skip-heavy",
        action="store_true",
        help="Skip seed/public/aggregate re-execution; rebuild reports from existing outputs.",
    )
    parser.add_argument(
        "--require-clean-start",
        action="store_true",
        help="Fail if the source tree is dirty before the run.",
    )
    parser.add_argument(
        "--verify-deterministic",
        action="store_true",
        help="Run two full staging pipelines and verify normalized artifact equality.",
    )
    parser.add_argument(
        "--preflight-only",
        action="store_true",
        help="Only run clean/dependency/path/schema/config checks; do not generate artifacts.",
    )
    parser.add_argument(
        "--model-id",
        default="mock_offline",
        help="Interop model_id (mock_offline always routes to smoke/; never formal).",
    )
    args = parser.parse_args()
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    config = _load_yaml_or_json(config_path) if config_path.exists() else {}

    dirty_before = _git_porcelain()
    clean_at_start = len(dirty_before) == 0
    head_at_start = _git_sha()
    behind = _behind_main_count()
    formal_freeze_allowed = behind == 0 and clean_at_start

    if args.require_clean_start and not clean_at_start:
        print("ERROR: source tree not clean at start", file=sys.stderr)
        for line in dirty_before:
            print(line, file=sys.stderr)
        print("Refusing to write freeze_status=passed or overwrite formal manifests.", file=sys.stderr)
        return 2

    preflight_errors = _preflight(config_path)
    if preflight_errors:
        for err in preflight_errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2

    if args.preflight_only:
        payload = {
            "preflight": "blocked" if behind > 0 else "passed",
            "source_tree_clean_at_start": clean_at_start,
            "source_commit_sha": head_at_start,
            "dirty_paths_before_run": _changed_paths(dirty_before),
            "behind_main": behind,
            "formal_freeze_allowed": False if behind > 0 else formal_freeze_allowed,
            "canonical_scenario_entrypoint": "scripts/run_scenario.py",
            "reason": "branch_behind_main" if behind > 0 else None,
        }
        if behind > 0:
            payload["preflight"] = "blocked"
            payload["reason"] = "branch_behind_main"
            payload["formal_freeze_allowed"] = False
        print(json.dumps(payload, indent=2))
        # Formal freeze blocked when behind + require-clean-start; engineering may still proceed.
        if behind > 0 and args.require_clean_start:
            return 2
        return 0 if (clean_at_start or not args.require_clean_start) else 2

    # Formal freeze must not proceed when behind main under --require-clean-start.
    # Engineering runs (without --require-clean-start) may continue.
    if behind > 0 and args.require_clean_start:
        print(
            json.dumps(
                {
                    "preflight": "blocked",
                    "reason": "branch_behind_main",
                    "behind_main": behind,
                    "formal_freeze_allowed": False,
                },
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2

    if args.allow_paid_llm:
        print(
            "NOTE: --allow-paid-llm acknowledged, but this entrypoint does not "
            "auto-execute paid LLM calls. Run real API experiments manually."
        )

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    # Staging is required for formal clean-start OR dual deterministic verification.
    use_staging = (bool(args.require_clean_start) or bool(args.verify_deterministic)) and not args.dry_run

    junit_path = REPO_ROOT / "outputs/fireagent_bench_v1/pytest_results.xml"
    freeze_failed_step: str | None = None
    deterministic_report: dict[str, Any] | None = None
    primary_root: Path | None = None
    interop_runner = Path("artifacts/firebench_interop_v1/runner_seed_curated")
    interop_eval = Path("artifacts/firebench_interop_v1/evaluator_seed_curated")
    awaiting_path = REPO_ROOT / "outputs/interop/test_public/formal/awaiting_real_model_predictions.json"
    pytest_cmd: list[str] | None = None

    if args.verify_deterministic and not args.dry_run:
        # Dual full staging pipelines: run_a (= run_id) and run_b (= run_id_rerun).
        run_a = REPO_ROOT / "outputs" / "freeze_staging" / run_id
        run_b = REPO_ROOT / "outputs" / "freeze_staging" / f"{run_id}_rerun"
        run_a.mkdir(parents=True, exist_ok=True)
        run_b.mkdir(parents=True, exist_ok=True)
        primary_root = run_a

        steps_a, interop_runner, interop_eval, awaiting_path = _build_pipeline_steps(
            staging_root=run_a,
            skip_heavy=args.skip_heavy,
            model_id=args.model_id,
            include_pytest=not args.skip_pytest,
            junit_path=junit_path,
        )
        if not args.skip_pytest:
            pytest_cmd = steps_a[-1]
        env_a = _staging_env(run_a)
        code_a, failed_a = _run_pipeline(
            steps_a,
            dry_run=False,
            env=env_a,
            staging_root=run_a,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code_a != 0:
            freeze_failed_step = failed_a
            return code_a

        awaiting_path.parent.mkdir(parents=True, exist_ok=True)
        awaiting_path.write_text(
            json.dumps(_awaiting_formal_payload(), indent=2) + "\n", encoding="utf-8"
        )

        steps_b, _runner_b, _eval_b, awaiting_b = _build_pipeline_steps(
            staging_root=run_b,
            skip_heavy=args.skip_heavy,
            model_id=args.model_id,
            include_pytest=False,  # pytest once on run_a; second round is artifact regen
            junit_path=None,
        )
        env_b = _staging_env(run_b)
        code_b, failed_b = _run_pipeline(
            steps_b,
            dry_run=False,
            env=env_b,
            staging_root=run_b,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code_b != 0:
            # Second-round failure => deterministic failed; do not publish.
            deterministic_report = {
                "deterministic_regeneration_passed": False,
                "compared_file_count": 0,
                "mismatches": [],
                "second_round_failed_step": failed_b,
                "second_round_return_code": code_b,
            }
            det_path = run_a / "validators" / "deterministic_validator.json"
            _write_json(det_path, deterministic_report)
            (run_a / "deterministic_report.json").write_text(
                json.dumps(deterministic_report, indent=2) + "\n", encoding="utf-8"
            )
            print(
                "ERROR: second staging pipeline failed; "
                "deterministic_regeneration_passed=false; freeze_status=failed",
                file=sys.stderr,
            )
            freeze_failed_step = failed_b
            # Fall through to write failed manifest without publishing.
        else:
            awaiting_b.parent.mkdir(parents=True, exist_ok=True)
            awaiting_b.write_text(
                json.dumps(_awaiting_formal_payload(), indent=2) + "\n", encoding="utf-8"
            )
            deterministic_report = compare_deterministic_trees(
                run_a,
                run_b,
                DETERMINISTIC_COMPARE_PATHS,
            )
            det_path = run_a / "validators" / "deterministic_validator.json"
            _write_json(det_path, deterministic_report)
            (run_a / "deterministic_report.json").write_text(
                json.dumps(deterministic_report, indent=2) + "\n", encoding="utf-8"
            )
            if not deterministic_report.get("deterministic_regeneration_passed"):
                print("ERROR: deterministic regeneration mismatch", file=sys.stderr)
                print(json.dumps(deterministic_report, indent=2), file=sys.stderr)

    elif use_staging:
        primary_root = REPO_ROOT / "outputs" / "freeze_staging" / run_id
        primary_root.mkdir(parents=True, exist_ok=True)
        steps, interop_runner, interop_eval, awaiting_path = _build_pipeline_steps(
            staging_root=primary_root,
            skip_heavy=args.skip_heavy,
            model_id=args.model_id,
            include_pytest=not args.skip_pytest,
            junit_path=junit_path,
        )
        if not args.skip_pytest:
            pytest_cmd = steps[-1]
        code, failed = _run_pipeline(
            steps,
            dry_run=args.dry_run,
            env=_staging_env(primary_root),
            staging_root=primary_root,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code != 0:
            return code
        if not args.dry_run:
            awaiting_path.parent.mkdir(parents=True, exist_ok=True)
            awaiting_path.write_text(
                json.dumps(_awaiting_formal_payload(), indent=2) + "\n", encoding="utf-8"
            )
    else:
        steps, interop_runner, interop_eval, awaiting_path = _build_pipeline_steps(
            staging_root=None,
            skip_heavy=args.skip_heavy,
            model_id=args.model_id,
            include_pytest=not args.skip_pytest,
            junit_path=junit_path,
        )
        if not args.skip_pytest:
            pytest_cmd = steps[-1]
        code, failed = _run_pipeline(
            steps,
            dry_run=args.dry_run,
            env=None,
            staging_root=None,
            head_at_start=head_at_start,
            clean_at_start=clean_at_start,
        )
        if code != 0:
            freeze_failed_step = failed
            return code
        if not args.dry_run:
            awaiting_path.parent.mkdir(parents=True, exist_ok=True)
            awaiting_path.write_text(
                json.dumps(_awaiting_formal_payload(), indent=2) + "\n", encoding="utf-8"
            )

    if not args.dry_run and not use_staging:
        # Staging runs already wrote registry under the staging root; avoid
        # overwriting formal outputs before validators / transactional publish.
        write_result_registry()
        update_summary_file(build_result_registry())

    dirty_after = [] if args.dry_run else _git_porcelain()
    pytest_result: dict[str, Any] | None = None
    if not args.dry_run and pytest_cmd and junit_path.is_file():
        _run(
            [
                sys.executable,
                "scripts/evaluation/fireagent_bench/write_test_status.py",
                "--junitxml",
                str(junit_path),
                "--output",
                str(TEST_STATUS_REPORT),
                "--clean-at-start",
                "--artifact-result",
                "passed" if freeze_failed_step is None else "failed",
                "--command",
                *pytest_cmd,
            ],
            dry_run=False,
        )
        pytest_result = {"junitxml": str(junit_path), "command": " ".join(pytest_cmd)}

    validator_dir = (
        primary_root / "validators"
        if primary_root is not None
        else REPO_ROOT / "outputs/fireagent_bench_v1/validators"
    )
    head_errors: list[str] = []
    validator_results: dict[str, Any]
    if not args.dry_run:
        registry_path = (
            primary_root / "outputs/fireagent_bench_v1/result_registry.json"
            if primary_root is not None
            and (primary_root / "outputs/fireagent_bench_v1/result_registry.json").is_file()
            else REPO_ROOT / "outputs/fireagent_bench_v1/result_registry.json"
        )
        interop_root = (
            primary_root / "outputs/interop"
            if primary_root is not None
            else REPO_ROOT / "outputs/interop"
        )
        # Ensure formal tree only has awaiting status (never mock-as-formal).
        if primary_root is not None:
            formal_dir = primary_root / "outputs/interop/test_public/formal"
            formal_dir.mkdir(parents=True, exist_ok=True)
            awaiting_path = formal_dir / "awaiting_real_model_predictions.json"
            if not awaiting_path.is_file():
                awaiting_path.write_text(
                    json.dumps(_awaiting_formal_payload(), indent=2) + "\n", encoding="utf-8"
                )

        validator_results, head_errors = _run_validators(
            validator_dir=validator_dir,
            head_at_start=head_at_start,
            interop_runner=interop_runner if interop_runner.is_absolute() else REPO_ROOT / interop_runner,
            interop_eval=interop_eval if interop_eval.is_absolute() else REPO_ROOT / interop_eval,
            interop_root=interop_root,
            registry_path=registry_path,
            summary_path=PAPER_REPORTS_DIR / "fireagent_bench_summary.md",
            paper_path=PAPER_REPORTS_DIR / "fireagent_bench_paper_style_report.md",
            deterministic_report=deterministic_report,
        )
    else:
        validator_results = {
            "head_consistency_passed": False,
            "interop_runner_leakage_scan_passed": False,
            "mock_formal_isolation_passed": False,
            "all_reports_synced": False,
            "all_checksums_valid": False,
            "deterministic_regeneration_passed": None,
        }

    manifest = build_manifest(
        config,
        config_path,
        clean_at_start=clean_at_start,
        dirty_before=dirty_before,
        dirty_after=dirty_after,
        pytest_result=pytest_result,
    )
    det_ok = validator_results.get("deterministic_regeneration_passed")
    passed = (
        freeze_failed_step is None
        and not head_errors
        and not manifest["unexpected_changed_paths"]
        and (det_ok is None or det_ok is True)
        and (clean_at_start if args.require_clean_start else True)
        and all(
            validator_results.get(key) is not False
            for key in (
                "head_consistency_passed",
                "interop_runner_leakage_scan_passed",
                "mock_formal_isolation_passed",
                "all_reports_synced",
                "all_checksums_valid",
            )
        )
    )
    # Second-round / deterministic failure forces freeze_status=failed.
    if det_ok is False:
        passed = False

    manifest["freeze_status"] = "passed" if passed else "failed"
    manifest["deterministic_regeneration_passed"] = validator_results.get(
        "deterministic_regeneration_passed"
    )
    manifest["deterministic_report"] = deterministic_report
    manifest["interop_runner_leakage_scan_passed"] = validator_results.get(
        "interop_runner_leakage_scan_passed"
    )
    manifest["mock_formal_isolation_passed"] = validator_results.get(
        "mock_formal_isolation_passed"
    )
    manifest["all_checksums_valid"] = validator_results.get("all_checksums_valid")
    manifest["all_reports_synced"] = validator_results.get("all_reports_synced")
    manifest["head_consistency_passed"] = validator_results.get("head_consistency_passed")
    manifest["validator_evidence_dir"] = str(validator_dir).replace("\\", "/")
    manifest["canonical_scenario_entrypoint"] = "scripts/run_scenario.py"
    manifest["formal_eligible"] = False
    manifest["paper_ready"] = False
    manifest["formal_freeze_allowed"] = formal_freeze_allowed and behind == 0
    manifest["head_consistency_errors"] = head_errors
    manifest["remaining_blockers"] = [
        "expert annotation",
        "private test",
        "external baseline",
        "real model experiments",
        "formal statistical comparison",
    ]
    if head_errors:
        print("ERROR: HEAD consistency failed:", head_errors, file=sys.stderr)

    if not args.dry_run:
        if (args.require_clean_start and not passed) or det_ok is False:
            fail_root = primary_root or (REPO_ROOT / "outputs" / "freeze_staging" / run_id)
            fail_root.mkdir(parents=True, exist_ok=True)
            fail_manifest = fail_root / "paper_artifact_manifest.failed.json"
            fail_manifest.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                f"freeze failed; formal artifacts not overwritten; see {fail_manifest}",
                file=sys.stderr,
            )
            if det_ok is False:
                return 4
            return 3
        PAPER_MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
        PAPER_ARTIFACT_MANIFEST.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"wrote {PAPER_ARTIFACT_MANIFEST}")
        if use_staging and passed and primary_root is not None:
            publish_report = _atomic_publish(primary_root)
            if publish_report.get("publish_status") != "passed":
                print(
                    f"ERROR: transactional publish failed: {publish_report}",
                    file=sys.stderr,
                )
                return 3
            print(f"publish_status={publish_report.get('publish_status')}")
        if manifest["unexpected_changed_paths"]:
            print(
                "ERROR: unexpected non-artifact paths changed:",
                manifest["unexpected_changed_paths"],
                file=sys.stderr,
            )
            return 3
    else:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0 if passed or not args.require_clean_start else 3


if __name__ == "__main__":
    raise SystemExit(main())
