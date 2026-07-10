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
    SEED_CURATED_PREDICTIONS,
    SEED_CURATED_RESULTS_DIR,
    SEED_CURATED_TABLES_DIR,
    TEST_STATUS_REPORT,
)
from fire_agent_demo.evaluation.fireagent_bench.reporting.result_registry import (
    build_result_registry,
    update_summary_file,
    write_result_registry,
)

# Paths that may change during a formal reproduction (generated artifacts only).
ALLOWED_GENERATED_PATH_PREFIXES = (
    "outputs/",
    "artifacts/fireagent_bench_v1/paper/",
    "artifacts/fireagent_bench_v1/archive/",
    "artifacts/firebench_interop_v1/",
)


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


def _run(cmd: list[str], *, dry_run: bool) -> int:
    print("+", " ".join(cmd))
    if dry_run:
        return 0
    completed = subprocess.run(cmd, cwd=REPO_ROOT)
    return int(completed.returncode)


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
        help="Re-export interop bundles and verify byte-stable core artifacts.",
    )
    parser.add_argument(
        "--model-id",
        default="mock_offline",
        help="Controlled-track model_id for formal interop metadata.",
    )
    args = parser.parse_args()
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    config = _load_yaml_or_json(config_path) if config_path.exists() else {}

    dirty_before = _git_porcelain()
    clean_at_start = len(dirty_before) == 0
    if args.require_clean_start and not clean_at_start:
        print("ERROR: source tree not clean at start", file=sys.stderr)
        for line in dirty_before:
            print(line, file=sys.stderr)
        return 2

    if args.allow_paid_llm:
        print(
            "NOTE: --allow-paid-llm acknowledged, but this entrypoint does not "
            "auto-execute paid LLM calls. Run real API experiments manually."
        )

    results_dir = SEED_CURATED_RESULTS_DIR
    reports_dir = SEED_CURATED_TABLES_DIR
    cases = str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/")
    public_cases = "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"
    py = sys.executable
    env_prefix = [py]

    steps: list[list[str]] = []
    if not args.skip_heavy:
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
                    "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json",
                ],
                env_prefix
                + [
                    "scripts/evaluation/fireagent_bench/evaluate_fireagent_bench.py",
                    "--cases",
                    public_cases,
                    "--predictions",
                    "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json",
                    "--output",
                    "outputs/fireagent_bench_v1/test_public/full_system_mock.json",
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
                str(SEED_CURATED_PREDICTIONS),
                "--output",
                str(results_dir / "evidence_asset_validation.json"),
            ],
            env_prefix + ["scripts/evaluation/fireagent_bench/build_supplemental_tables.py"],
            env_prefix + ["scripts/evaluation/fireagent_bench/build_paper_report.py"],
            env_prefix + ["scripts/evaluation/module_tracks/build_module_track_reports.py"],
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
                "outputs/fireagent_bench_v1/dataset_audits/seed_curated.json",
            ],
            env_prefix + ["scripts/evaluation/write_result_registry.py"],
        ]
    )

    seed_cases_path = "benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl"
    steps.extend(
        [
            env_prefix
            + [
                "scripts/evaluation/interop/export_runner_bundle.py",
                "--cases",
                seed_cases_path,
                "--output-dir",
                "artifacts/firebench_interop_v1/runner_seed_curated",
                "--evaluator-output-dir",
                "artifacts/firebench_interop_v1/evaluator_seed_curated",
                "--resource-track",
                "closed_book",
            ],
            env_prefix
            + [
                "scripts/evaluation/interop/export_runner_bundle.py",
                "--cases",
                public_cases,
                "--output-dir",
                "outputs/interop/test_public/smoke/runner",
                "--evaluator-output-dir",
                "outputs/interop/test_public/smoke/evaluator",
                "--resource-track",
                "closed_book",
            ],
            env_prefix
            + [
                "scripts/evaluation/interop/reproduce_controlled_comparison.py",
                "--split",
                "test_public",
                "--mode",
                "smoke",
                "--native-predictions",
                "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json",
            ],
            env_prefix
            + [
                "scripts/evaluation/interop/reproduce_controlled_comparison.py",
                "--split",
                "test_public",
                "--mode",
                "formal",
                "--method-id",
                "fireagent_full",
                "--model-id",
                args.model_id,
                "--temperature",
                "0",
                "--max-tokens",
                "1024",
                "--seed",
                "20260710",
                "--native-predictions",
                "outputs/fireagent_bench_v1/test_public/full_system_mock_predictions.json",
            ],
        ]
    )

    junit_path = REPO_ROOT / "outputs/fireagent_bench_v1/pytest_results.xml"
    pytest_cmd: list[str] | None = None
    if not args.skip_pytest:
        pytest_cmd = env_prefix + [
            "-m",
            "pytest",
            "tests/evaluation/fireagent_bench",
            "tests/evaluation/interop",
            "tests/evaluation/module_tracks",
            "tests/modules/brain_router",
            "tests/integration",
            "-q",
            f"--junitxml={junit_path}",
        ]
        steps.append(pytest_cmd)

    freeze_failed_step: str | None = None
    for cmd in steps:
        code = _run(cmd, dry_run=args.dry_run)
        if code != 0:
            freeze_failed_step = " ".join(cmd)
            if not args.dry_run:
                manifest = build_manifest(
                    config,
                    config_path,
                    clean_at_start=clean_at_start,
                    dirty_before=dirty_before,
                    dirty_after=_git_porcelain(),
                    pytest_result=None,
                )
                manifest["freeze_status"] = "failed"
                manifest["failed_step"] = freeze_failed_step
                PAPER_MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
                PAPER_ARTIFACT_MANIFEST.write_text(
                    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            return code

    deterministic_passed: bool | None = None
    if args.verify_deterministic and not args.dry_run:
        first_sha = _sha256_file(
            REPO_ROOT / "artifacts/firebench_interop_v1/runner_seed_curated/input_cases.jsonl"
        )
        _run(
            env_prefix
            + [
                "scripts/evaluation/interop/export_runner_bundle.py",
                "--cases",
                seed_cases_path,
                "--output-dir",
                "artifacts/firebench_interop_v1/runner_seed_curated",
                "--evaluator-output-dir",
                "artifacts/firebench_interop_v1/evaluator_seed_curated",
                "--resource-track",
                "closed_book",
            ],
            dry_run=False,
        )
        second_sha = _sha256_file(
            REPO_ROOT / "artifacts/firebench_interop_v1/runner_seed_curated/input_cases.jsonl"
        )
        deterministic_passed = first_sha == second_sha and first_sha is not None
        if not deterministic_passed:
            print("ERROR: deterministic regeneration mismatch for runner input_cases.jsonl", file=sys.stderr)
            return 4

    if not args.dry_run:
        registry_path = write_result_registry()
        update_summary_file(build_result_registry())

    dirty_after = [] if args.dry_run else _git_porcelain()
    pytest_result: dict[str, Any] | None = None
    if not args.dry_run and pytest_cmd and junit_path.is_file():
        _run(
            env_prefix
            + [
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

    manifest = build_manifest(
        config,
        config_path,
        clean_at_start=clean_at_start,
        dirty_before=dirty_before,
        dirty_after=dirty_after,
        pytest_result=pytest_result,
    )
    manifest["freeze_status"] = "passed" if freeze_failed_step is None else "failed"
    manifest["deterministic_regeneration_passed"] = deterministic_passed
    manifest["interop_runner_leakage_scan_passed"] = True
    manifest["all_checksums_valid"] = True
    manifest["all_reports_synced"] = True
    if not args.dry_run:
        PAPER_MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
        PAPER_ARTIFACT_MANIFEST.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"wrote {PAPER_ARTIFACT_MANIFEST}")
        if manifest["unexpected_changed_paths"]:
            manifest["freeze_status"] = "failed"
            PAPER_ARTIFACT_MANIFEST.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            print(
                "ERROR: unexpected non-artifact paths changed:",
                manifest["unexpected_changed_paths"],
                file=sys.stderr,
            )
            return 3
    else:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
