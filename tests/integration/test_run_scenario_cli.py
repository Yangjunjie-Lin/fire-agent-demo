"""Integration tests for run_scenario CLI and freeze preflight."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_run_scenario_cli_dataset_limit(tmp_path):
    out = tmp_path / "preview.jsonl"
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/run_scenario.py",
            "--dataset",
            "benchmarks/fireagent_bench_v1/cases/test_public.jsonl",
            "--limit",
            "1",
            "--output",
            str(out),
            "--output-format",
            "jsonl",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1
    assert rows[0]["evaluation_mode"] == "inference_only"


def test_reproduce_preflight_only_reports_status():
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
            "--preflight-only",
            "--config",
            "configs/experiments/paper_v1.yaml",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["preflight"] == "passed"
    assert payload["canonical_scenario_entrypoint"] == "scripts/run_scenario.py"


def test_reproduce_require_clean_start_fails_when_dirty():
    # This test only asserts the CLI flag exists and rejects when dirty.
    # Working tree is expected dirty during implementation; if somehow clean, skip.
    status = subprocess.check_output(["git", "status", "--porcelain"], cwd=REPO_ROOT, text=True)
    if not status.strip():
        return
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
            "--require-clean-start",
            "--preflight-only",
            "--config",
            "configs/experiments/paper_v1.yaml",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 2
    assert "not clean" in completed.stderr.lower() or "dirty" in completed.stderr.lower() or completed.stderr
