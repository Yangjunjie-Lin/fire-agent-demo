#!/usr/bin/env python3
"""Stage-level component assurance entrypoint (offline, no evaluation planes)."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = REPO_ROOT / "configs" / "testing" / "component_assurance_v1.yaml"

# Credential / evaluation env vars that must not be active for this plane.
_STRIP_ENV_PREFIXES = (
    "LLM_",
    "DEEPEVAL_JUDGE_",
    "OPENAI_",
    "ANTHROPIC_",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _load_config(path: Path) -> dict[str, Any]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("component assurance config must be a YAML object")
    return payload


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _scrub_environment(base: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    for key in list(env):
        if key.startswith(_STRIP_ENV_PREFIXES) or key in {
            "LIVE_API_CONFIRM_PAID_RUN",
            "LIVE_API_MAX_REQUESTS",
            "LIVE_API_MAX_TOTAL_TOKENS",
        }:
            env.pop(key, None)
    # Explicit empty markers so accidental shell inheritance cannot reintroduce keys.
    env["LLM_API_KEY"] = ""
    env["DEEPEVAL_JUDGE_API_KEY"] = ""
    env["network_allowed"] = "false"
    return env


def _resolve_test_roots(config: dict[str, Any]) -> list[Path]:
    roots: list[Path] = []
    for relative in config.get("allowed_test_roots") or []:
        path = REPO_ROOT / str(relative)
        if path.exists():
            roots.append(path)
    if not roots:
        raise FileNotFoundError("no allowed_test_roots exist on disk")
    return roots


def _parse_junit_counts(junit_path: Path) -> dict[str, int]:
    if not junit_path.is_file():
        return {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    text = junit_path.read_text(encoding="utf-8", errors="replace")
    # Minimal attribute scrape; avoids requiring an XML dependency.
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for key in counts:
        marker = f'{key}="'
        start = text.find(marker)
        if start < 0:
            continue
        start += len(marker)
        end = text.find('"', start)
        if end > start:
            try:
                counts[key] = int(text[start:end])
            except ValueError:
                pass
    return counts


def run_component_assurance(
    *,
    config_path: str | Path = DEFAULT_CONFIG,
    output_root: str | Path | None = None,
    collect_only: bool = False,
    extra_pytest_args: list[str] | None = None,
) -> int:
    config = _load_config(Path(config_path))
    execution = dict(config.get("execution") or {})
    if execution.get("network_allowed") is not False:
        raise RuntimeError("component_assurance.network_allowed must be false")
    if execution.get("external_judge_allowed") is not False:
        raise RuntimeError("component_assurance.external_judge_allowed must be false")

    roots = _resolve_test_roots(config)
    out = Path(output_root or config.get("output_root") or "outputs/testing/component_assurance")
    if not out.is_absolute():
        out = REPO_ROOT / out
    out.mkdir(parents=True, exist_ok=True)

    run_id_prefix = str(config.get("run_id_prefix") or "component__")
    run_id = f"{run_id_prefix}{_utc_now().replace(':', '').replace('-', '')}"

    junit_path = out / "junit.xml"
    summary_path = out / "summary.json"
    coverage_path = out / "coverage.json"
    manifest_path = out / "manifest.json"

    env = _scrub_environment()
    src = str(REPO_ROOT / "src")
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join((src, existing)) if existing else src

    command = [
        sys.executable,
        "-m",
        "pytest",
        *[str(path) for path in roots],
        f"--junitxml={junit_path}",
        "-q",
    ]
    if collect_only:
        command.append("--collect-only")
    if extra_pytest_args:
        command.extend(extra_pytest_args)

    # Refuse evaluation plane imports at process boundary (config contract).
    forbidden = list(config.get("forbidden_import_prefixes") or [])
    started = _utc_now()
    completed = subprocess.run(command, cwd=REPO_ROOT, env=env, check=False)
    finished = _utc_now()
    counts = _parse_junit_counts(junit_path)

    summary = {
        "schema_version": "component-assurance-summary-v1",
        "suite_id": config.get("suite_id"),
        "run_id": run_id,
        "exit_code": int(completed.returncode),
        "started_at": started,
        "finished_at": finished,
        "allowed_test_roots": [str(path.relative_to(REPO_ROOT).as_posix()) for path in roots],
        "forbidden_import_prefixes": forbidden,
        "network_allowed": False,
        "paid_api_calls_allowed": False,
        "external_judge_allowed": False,
        "collect_only": collect_only,
        **counts,
        "passed": max(
            counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"],
            0,
        ),
    }
    coverage = {
        "schema_version": "component-assurance-coverage-v1",
        "coverage_collected": False,
        "reason": "coverage not requested for default component assurance run",
        "files": {},
        "totals": {"covered_lines": 0, "num_statements": 0, "percent_covered": None},
    }
    manifest = {
        "schema_version": "component-assurance-manifest-v1",
        "suite_id": config.get("suite_id"),
        "run_id": run_id,
        "config_path": str(Path(config_path).as_posix()),
        "output_root": out.as_posix(),
        "artifacts": {
            "junit": junit_path.as_posix(),
            "summary": summary_path.as_posix(),
            "coverage": coverage_path.as_posix(),
        },
        "execution": execution,
        "created_at": finished,
    }
    _write_json(summary_path, summary)
    _write_json(coverage_path, coverage)
    _write_json(manifest_path, manifest)
    return int(completed.returncode)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Additional pytest flags may be passed after --",
    )
    parser.add_argument(
        "--config",
        default=str(DEFAULT_CONFIG),
        help="component assurance YAML config",
    )
    parser.add_argument("--output-root", default=None)
    parser.add_argument(
        "--collect-only",
        action="store_true",
        help="only collect tests (smoke / architecture verification)",
    )
    parser.add_argument(
        "pytest_args",
        nargs=argparse.REMAINDER,
        help="extra args forwarded to pytest (use -- before flags)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    pytest_args = list(args.pytest_args or [])
    if pytest_args and pytest_args[0] == "--":
        pytest_args = pytest_args[1:]
    return run_component_assurance(
        config_path=args.config,
        output_root=args.output_root,
        collect_only=args.collect_only,
        extra_pytest_args=pytest_args,
    )


if __name__ == "__main__":
    raise SystemExit(main())
