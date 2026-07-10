#!/usr/bin/env python3
"""Single entrypoint for regenerating paper-facing evaluation artifacts.

This script orchestrates offline/mock-safe reproduction only by default.
Paid LLM API runs require an explicit --allow-paid-llm flag and are not
executed automatically.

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

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_ARTIFACT_MANIFEST,
    PAPER_MANIFESTS_DIR,
    SEED_CURATED_CASES,
    SEED_CURATED_PREDICTIONS,
    SEED_CURATED_RESULTS_DIR,
    SEED_CURATED_TABLES_DIR,
)


REPO_ROOT = Path(__file__).resolve().parents[3]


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


def _load_yaml_or_json(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError:
            # Minimal fallback for simple key: value configs used in this repo.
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


def build_manifest(config: dict[str, Any], config_path: Path) -> dict[str, Any]:
    case_path = REPO_ROOT / str(
        config.get(
            "seed_cases",
            str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/"),
        )
    )
    dirty = False
    try:
        dirty = bool(
            subprocess.check_output(
                ["git", "status", "--porcelain"],
                cwd=REPO_ROOT,
                text=True,
            ).strip()
        )
    except Exception:
        dirty = True
    branch = "unknown"
    try:
        branch = subprocess.check_output(
            ["git", "branch", "--show-current"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
    except Exception:
        pass
    seed_eval = results_path = SEED_CURATED_RESULTS_DIR / "full_system_mock.json"
    return {
        "schema": "paper_artifact_manifest_v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "commit_sha": _git_sha(),
        "git_dirty": dirty,
        "branch": branch,
        "dataset_sha": _sha256_file(case_path),
        "split_sha": {
            "seed_curated": _sha256_file(SEED_CURATED_CASES),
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
        "exact_commands": [
            "python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml"
        ],
        "notes": [
            "mock results are engineering-only and must not enter final paper leaderboards",
            "seed_curated is synthetic/template-based/single-curator",
            "legacy_internal_aggregate is an internal aggregate (formerly misnamed external_holdout); not external generalization",
            "git_dirty=true means this manifest must not be claimed as a clean reproduction",
        ],
    }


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
    parser.add_argument(
        "--skip-pytest",
        action="store_true",
    )
    args = parser.parse_args()
    config_path = args.config if args.config.is_absolute() else REPO_ROOT / args.config
    config = _load_yaml_or_json(config_path) if config_path.exists() else {}

    if args.allow_paid_llm:
        print(
            "NOTE: --allow-paid-llm acknowledged, but this entrypoint does not "
            "auto-execute paid LLM calls. Run real API experiments manually."
        )

    results_dir = SEED_CURATED_RESULTS_DIR
    reports_dir = SEED_CURATED_TABLES_DIR
    cases = str(SEED_CURATED_CASES.relative_to(REPO_ROOT)).replace("\\", "/")
    py = sys.executable
    env_prefix = [py]

    steps = [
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
            "scripts/evaluation/fireagent_bench/validate_evidence_assets.py",
            "--predictions",
            str(SEED_CURATED_PREDICTIONS),
            "--output",
            str(results_dir / "evidence_asset_validation.json"),
        ],
        env_prefix + ["scripts/evaluation/fireagent_bench/build_supplemental_tables.py"],
        env_prefix + ["scripts/evaluation/fireagent_bench/build_paper_report.py"],
        env_prefix
        + [
            "scripts/evaluation/interop/export_runner_bundle.py",
            "--output-dir",
            "artifacts/firebench_interop_v1/runner_seed_curated",
            "--evaluator-output-dir",
            "artifacts/firebench_interop_v1/evaluator_seed_curated",
        ],
        env_prefix
        + ["scripts/evaluation/module_tracks/build_module_track_reports.py"],
    ]
    if not args.skip_pytest:
        steps.append(env_prefix + ["-m", "pytest", "tests/evaluation/fireagent_bench", "-q"])

    for cmd in steps:
        code = _run(cmd, dry_run=args.dry_run)
        if code != 0:
            return code

    manifest = build_manifest(config, config_path)
    out = PAPER_ARTIFACT_MANIFEST
    if not args.dry_run:
        PAPER_MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {out}")
    else:
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
