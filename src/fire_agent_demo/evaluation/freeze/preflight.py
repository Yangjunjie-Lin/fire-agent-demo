"""Git state, behind-main, config/schema/path/dependency preflight checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (
    REPO_ROOT,
    SEED_CURATED_CASES,
)
from fire_agent_demo.evaluation.freeze.plan import ALLOWED_GENERATED_PATH_PREFIXES


def git_sha(*, repo_root: Path = REPO_ROOT) -> str:
    try:
        return (
            subprocess.check_output(
                ["git", "rev-parse", "HEAD"],
                cwd=repo_root,
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
        )
    except Exception:
        return "unknown"


def git_porcelain(*, repo_root: Path = REPO_ROOT) -> list[str]:
    try:
        text = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=repo_root,
            text=True,
        )
    except Exception:
        return ["<git-status-unavailable>"]
    return [line for line in text.splitlines() if line.strip()]


def changed_paths(porcelain: list[str]) -> list[str]:
    paths: list[str] = []
    for line in porcelain:
        # formats: " M path", "?? path", "R  a -> b"
        body = line[3:] if len(line) > 3 else line
        if " -> " in body:
            body = body.split(" -> ", 1)[1]
        paths.append(body.replace("\\", "/").strip())
    return paths


def unexpected_changes(changed: list[str]) -> list[str]:
    unexpected: list[str] = []
    for path in changed:
        if any(path.startswith(prefix) for prefix in ALLOWED_GENERATED_PATH_PREFIXES):
            continue
        unexpected.append(path)
    return unexpected


def behind_main_count(*, repo_root: Path = REPO_ROOT) -> int | None:
    try:
        text = subprocess.check_output(
            ["git", "rev-list", "--left-right", "--count", "main...HEAD"],
            cwd=repo_root,
            text=True,
        ).strip()
        left, _right = text.split()
        return int(left)
    except Exception:
        return None


def behind_main_count_or_zero(*, repo_root: Path = REPO_ROOT) -> int:
    behind = behind_main_count(repo_root=repo_root)
    if behind is None:
        return 0
    return behind


def load_yaml_or_json(path: Path) -> dict[str, Any]:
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


def run_preflight(config_path: Path, *, repo_root: Path = REPO_ROOT) -> list[str]:
    """Return preflight error messages (empty list means checks passed)."""
    errors: list[str] = []
    required = [
        config_path,
        SEED_CURATED_CASES,
        repo_root / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl",
        repo_root / "schemas/fireagent_bench_v1/case.schema.json",
        repo_root / "schemas/firebench_interop_v1/prediction_schema.json",
        repo_root / "schemas/scenario_run_v1/output.schema.json",
        repo_root / "scripts/run_scenario.py",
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
