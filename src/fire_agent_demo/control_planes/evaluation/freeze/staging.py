"""Staging A/B execution helpers and failure capture for freeze runs."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import REPO_ROOT


def write_json(path: Path, payload: dict[str, Any]) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def awaiting_formal_payload() -> dict[str, Any]:
    return {
        "status": "awaiting_real_model_predictions",
        "formal_result": False,
        "rankable": False,
        "unrankable_reason": "mock_or_fixture_result",
        "note": "Offline freeze generates smoke engineering results only; formal awaits real models.",
    }


def write_awaiting_formal(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(awaiting_formal_payload(), indent=2) + "\n", encoding="utf-8"
    )


def staging_env(staging_root: Path) -> dict[str, str]:
    """Point child scripts at staging roots when they honor FIREAGENT_* env vars."""
    env = os.environ.copy()
    env["FIREAGENT_OUTPUT_ROOT"] = str(staging_root / "outputs")
    env["FIREAGENT_ARTIFACT_ROOT"] = str(staging_root / "artifacts")
    return env


def run_command(
    cmd: list[str],
    *,
    dry_run: bool,
    env: dict[str, str] | None = None,
    repo_root: Path = REPO_ROOT,
) -> int:
    print("+", " ".join(cmd))
    if dry_run:
        return 0
    completed = subprocess.run(cmd, cwd=repo_root, env=env)
    return int(completed.returncode)


def run_pipeline(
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
        code = run_command(cmd, dry_run=dry_run, env=env)
        if code != 0:
            failed_step = " ".join(cmd)
            if staging_root is not None:
                fail_log = staging_root / "freeze_failed.json"
                write_json(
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
