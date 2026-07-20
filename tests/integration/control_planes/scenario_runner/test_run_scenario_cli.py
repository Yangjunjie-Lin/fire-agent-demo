"""Integration tests for run_scenario CLI and freeze preflight."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT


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


def test_run_scenario_evaluate_dataset(tmp_path):
    out = tmp_path / "evaluated.json"
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/run_scenario.py",
            "--dataset",
            "benchmarks/fireagent_bench_v1/cases/test_public.jsonl",
            "--limit",
            "1",
            "--evaluate",
            "--output-format",
            "json",
            "--output",
            str(out),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "fireagent-scenario-batch-v1"
    assert payload["evaluation_mode"] == "gold_scored"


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
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["preflight"] in {"passed", "blocked"}
    assert payload["canonical_scenario_entrypoint"] == "scripts/run_scenario.py"
    assert "behind_main" in payload


def test_reproduce_require_clean_start_fails_when_dirty():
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
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 2
