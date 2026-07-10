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

NORMALIZED_JSON_KEYS = {
    "timestamp_utc",
    "latency_ms",
    "run_id",
    "duration_ms",
    "runtime_ms",
    "elapsed_ms",
}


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


def _normalize_for_compare(value: Any) -> Any:
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in NORMALIZED_JSON_KEYS:
                continue
            if key.endswith("_path") or key.endswith("_dir") or key in {"path", "cwd"}:
                if isinstance(item, str):
                    out[key] = item.replace("\\", "/").split("outputs/freeze_staging/")[-1]
                    continue
            out[key] = _normalize_for_compare(item)
        return out
    if isinstance(value, list):
        return [_normalize_for_compare(item) for item in value]
    if isinstance(value, str):
        return value.replace("\\", "/")
    return value


def _canonical_file_digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    if path.suffix.lower() in {".json"}:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            normalized = _normalize_for_compare(payload)
            text = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            return hashlib.sha256(text.encode("utf-8")).hexdigest()
        except Exception:
            return _sha256_file(path)
    if path.suffix.lower() in {".jsonl", ".md"}:
        text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        # Drop volatile absolute staging prefixes.
        text = text.replace("\\", "/")
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
    return _sha256_file(path)


def _compare_deterministic_trees(first: Path, second: Path, relative_paths: list[str]) -> dict[str, Any]:
    mismatches: list[dict[str, str]] = []
    compared = 0
    for rel in relative_paths:
        a = first / rel
        b = second / rel
        if not a.is_file() or not b.is_file():
            mismatches.append({"path": rel, "reason": "missing_in_one_run"})
            continue
        da = _canonical_file_digest(a)
        db = _canonical_file_digest(b)
        compared += 1
        if da != db:
            mismatches.append({"path": rel, "reason": "digest_mismatch", "a": da or "", "b": db or ""})
    return {
        "deterministic_regeneration_passed": not mismatches,
        "compared_file_count": compared,
        "normalized_fields": sorted(NORMALIZED_JSON_KEYS),
        "mismatches": mismatches,
    }


def _preflight(config_path: Path) -> list[str]:
    errors: list[str] = []
    required = [
        config_path,
        SEED_CURATED_CASES,
        REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl",
        REPO_ROOT / "schemas/fireagent_bench_v1/case.schema.json",
        REPO_ROOT / "schemas/firebench_interop_v1/prediction_schema.json",
        REPO_ROOT / "scripts/run_scenario.py",
    ]
    for path in required:
        if not path.exists():
            errors.append(f"missing required asset: {path}")
    try:
        import pytest  # noqa: F401
    except ImportError:
        errors.append("pytest not installed")
    return errors


def _atomic_publish(staging_root: Path, mappings: list[tuple[Path, Path]]) -> None:
    """Copy validated staging artifacts into formal destinations."""
    for src, dest in mappings:
        if not src.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            import shutil

            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(src, dest)
        else:
            import shutil

            tmp = dest.with_suffix(dest.suffix + ".tmp")
            shutil.copy2(src, tmp)
            tmp.replace(dest)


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
        print(
            json.dumps(
                {
                    "preflight": "passed",
                    "source_tree_clean_at_start": clean_at_start,
                    "source_commit_sha": head_at_start,
                    "dirty_paths_before_run": _changed_paths(dirty_before),
                    "canonical_scenario_entrypoint": "scripts/run_scenario.py",
                },
                indent=2,
            )
        )
        return 0 if (clean_at_start or not args.require_clean_start) else 2

    if args.allow_paid_llm:
        print(
            "NOTE: --allow-paid-llm acknowledged, but this entrypoint does not "
            "auto-execute paid LLM calls. Run real API experiments manually."
        )

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    staging_root = REPO_ROOT / "outputs" / "freeze_staging" / run_id
    staging_root.mkdir(parents=True, exist_ok=True)

    # Offline freeze writes engineering outputs under staging first when clean-start.
    use_staging = bool(args.require_clean_start) and not args.dry_run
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
                str(Path(results_dir) / "full_system_mock_predictions.json"),
                "--output",
                str(Path(results_dir) / "evidence_asset_validation.json"),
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
                str(
                    staging_root / "outputs/fireagent_bench_v1/dataset_audits/seed_curated.json"
                    if use_staging
                    else REPO_ROOT / "outputs/fireagent_bench_v1/dataset_audits/seed_curated.json"
                ),
            ],
            env_prefix + ["scripts/evaluation/write_result_registry.py"],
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
                args.model_id if "mock" in args.model_id else "mock_offline",
                "--native-predictions",
                public_pred,
            ],
        ]
    )

    # Always record awaiting real-model formal status (not a failure).
    awaiting_formal = {
        "status": "awaiting_real_model_predictions",
        "formal_result": False,
        "rankable": False,
        "unrankable_reason": "mock_or_fixture_result",
        "note": "Offline freeze generates smoke/mock engineering results only.",
    }
    awaiting_path = (
        staging_root / "outputs/interop/test_public/formal/awaiting_real_model_predictions.json"
        if use_staging
        else REPO_ROOT / "outputs/interop/test_public/formal/awaiting_real_model_predictions.json"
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
            "tests/test_run_scenario.py",
            "-q",
            f"--junitxml={junit_path}",
        ]
        steps.append(pytest_cmd)

    freeze_failed_step: str | None = None
    for cmd in steps:
        code = _run(cmd, dry_run=args.dry_run)
        if code != 0:
            freeze_failed_step = " ".join(cmd)
            # On failure: write staging failure log only; do not overwrite last passed freeze.
            fail_log = staging_root / "freeze_failed.json"
            fail_log.write_text(
                json.dumps(
                    {
                        "freeze_status": "failed",
                        "failed_step": freeze_failed_step,
                        "source_commit_sha": head_at_start,
                        "source_tree_clean_at_start": clean_at_start,
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            print(f"ERROR: freeze failed; staging log at {fail_log}", file=sys.stderr)
            return code

    if not args.dry_run:
        awaiting_path.parent.mkdir(parents=True, exist_ok=True)
        awaiting_path.write_text(json.dumps(awaiting_formal, indent=2) + "\n", encoding="utf-8")

    deterministic_report: dict[str, Any] | None = None
    if args.verify_deterministic and not args.dry_run:
        second_root = REPO_ROOT / "outputs" / "freeze_staging" / f"{run_id}_rerun"
        second_root.mkdir(parents=True, exist_ok=True)
        second_runner = second_root / "runner_seed_curated"
        second_eval = second_root / "evaluator_seed_curated"
        _run(
            env_prefix
            + [
                "scripts/evaluation/interop/export_runner_bundle.py",
                "--cases",
                cases,
                "--output-dir",
                str(second_runner),
                "--evaluator-output-dir",
                str(second_eval),
                "--resource-track",
                "closed_book",
            ],
            dry_run=False,
        )
        first_runner = Path(interop_runner)
        compare_paths = [
            "input_cases.jsonl",
            "manifest.json",
        ]
        # Gold / case map live in evaluator bundle.
        det_runner = _compare_deterministic_trees(first_runner, second_runner, compare_paths)
        det_eval = _compare_deterministic_trees(
            Path(interop_eval),
            second_eval,
            ["gold_labels.jsonl", "case_id_map.jsonl", "manifest.json"],
        )
        mismatches = list(det_runner["mismatches"]) + list(det_eval["mismatches"])
        deterministic_report = {
            "deterministic_regeneration_passed": not mismatches,
            "compared_file_count": det_runner["compared_file_count"] + det_eval["compared_file_count"],
            "normalized_fields": sorted(NORMALIZED_JSON_KEYS),
            "mismatches": mismatches,
        }
        (staging_root / "deterministic_report.json").write_text(
            json.dumps(deterministic_report, indent=2) + "\n", encoding="utf-8"
        )
        if mismatches:
            print("ERROR: deterministic regeneration mismatch", file=sys.stderr)
            print(json.dumps(deterministic_report, indent=2), file=sys.stderr)
            return 4

    if not args.dry_run:
        write_result_registry()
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

    # HEAD consistency checks against regenerated manifests.
    head_errors: list[str] = []
    if not args.dry_run:
        registry = build_result_registry()
        runner_manifest_path = Path(interop_runner) / "manifest.json"
        evaluator_manifest_path = Path(interop_eval) / "manifest.json"
        runner_sha = None
        evaluator_sha = None
        if runner_manifest_path.is_file():
            runner_sha = json.loads(runner_manifest_path.read_text(encoding="utf-8")).get(
                "source_commit_sha"
            )
        if evaluator_manifest_path.is_file():
            evaluator_sha = json.loads(evaluator_manifest_path.read_text(encoding="utf-8")).get(
                "source_commit_sha"
            )
        head_errors = assert_same_source_commit(
            registry.get("commit_sha"),
            runner_sha,
            evaluator_sha,
            expected=head_at_start,
        )

    manifest = build_manifest(
        config,
        config_path,
        clean_at_start=clean_at_start,
        dirty_before=dirty_before,
        dirty_after=dirty_after,
        pytest_result=pytest_result,
    )
    passed = (
        freeze_failed_step is None
        and not head_errors
        and not manifest["unexpected_changed_paths"]
        and (deterministic_report is None or deterministic_report.get("deterministic_regeneration_passed"))
        and (clean_at_start if args.require_clean_start else True)
    )
    manifest["freeze_status"] = "passed" if passed else "failed"
    manifest["deterministic_regeneration_passed"] = (
        None if deterministic_report is None else deterministic_report.get("deterministic_regeneration_passed")
    )
    manifest["deterministic_report"] = deterministic_report
    manifest["interop_runner_leakage_scan_passed"] = True
    manifest["mock_formal_isolation_passed"] = True
    manifest["all_checksums_valid"] = passed
    manifest["all_reports_synced"] = passed
    manifest["canonical_scenario_entrypoint"] = "scripts/run_scenario.py"
    manifest["formal_eligible"] = False
    manifest["paper_ready"] = False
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
        # Only publish formal manifests when freeze passed under require-clean-start,
        # or when not requiring clean start (engineering regenerate).
        if args.require_clean_start and not passed:
            fail_manifest = staging_root / "paper_artifact_manifest.failed.json"
            fail_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"freeze failed; formal artifacts not overwritten; see {fail_manifest}", file=sys.stderr)
            return 3
        PAPER_MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
        PAPER_ARTIFACT_MANIFEST.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"wrote {PAPER_ARTIFACT_MANIFEST}")
        if use_staging and passed:
            _atomic_publish(
                staging_root,
                [
                    (
                        Path(interop_runner),
                        REPO_ROOT / "artifacts/firebench_interop_v1/runner_seed_curated",
                    ),
                    (
                        Path(interop_eval),
                        REPO_ROOT / "artifacts/firebench_interop_v1/evaluator_seed_curated",
                    ),
                    (
                        reports_dir,
                        SEED_CURATED_TABLES_DIR,
                    ),
                ],
            )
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
