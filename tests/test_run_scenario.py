"""Unit tests for canonical scripts/run_scenario.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]


def load_run_scenario():
    path = REPO_ROOT / "scripts/run_scenario.py"
    spec = importlib.util.spec_from_file_location("run_scenario", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def rs():
    return load_run_scenario()


def test_single_scenario_json(rs, capsys):
    code = rs.main(["--scenario", "Electrical fire with heavy smoke.", "--output-format", "json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema_version"] == "fireagent-scenario-run-v1"
    assert payload["evaluation_mode"] == "inference_only"
    assert payload["evaluation"] is None
    assert payload["pipeline_trace"] is None
    assert payload["run_config"]["allow_persist"] is False
    assert payload["run_config"]["real_world_execution_allowed"] is False
    assert payload["run_config"]["paid_api_used"] is False


def test_single_scenario_jsonl(rs, capsys):
    code = rs.main(["--scenario", "Electrical fire.", "--output-format", "jsonl"])
    assert code == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.strip()]
    assert len(lines) == 1
    json.loads(lines[0])


def test_full_includes_trace(rs, capsys):
    code = rs.main(["--scenario", "Electrical fire.", "--full"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload["pipeline_trace"], dict)


def test_empty_scenario_fails(rs):
    assert rs.main(["--scenario", "   "]) == rs.EXIT_CLI


def test_limit_zero_fails(rs):
    code = rs.main(
        [
            "--dataset",
            str(REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"),
            "--limit",
            "0",
        ]
    )
    assert code == rs.EXIT_CLI


def test_mutual_exclusion(rs):
    code = rs.main(
        [
            "--scenario",
            "a",
            "--dataset",
            str(REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"),
        ]
    )
    assert code == rs.EXIT_CLI


def test_diagnostic_method_rejected(rs):
    code = rs.main(["--scenario", "Electrical fire.", "--method", "llm_only"])
    assert code == rs.EXIT_CLI


def test_evaluate_without_canonical_case_fails(rs):
    code = rs.main(["--scenario", "Electrical fire.", "--evaluate"])
    assert code == rs.EXIT_CLI


def test_dataset_json_batch(rs, tmp_path):
    out = tmp_path / "batch.json"
    code = rs.main(
        [
            "--dataset",
            str(REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"),
            "--limit",
            "2",
            "--output-format",
            "json",
            "--output",
            str(out),
        ]
    )
    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["schema_version"] == "fireagent-scenario-batch-v1"
    assert payload["run_count"] == 2


def test_dataset_evaluate_canonical(rs, tmp_path):
    out = tmp_path / "eval.json"
    code = rs.main(
        [
            "--dataset",
            str(REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"),
            "--limit",
            "2",
            "--evaluate",
            "--output-format",
            "json",
            "--output",
            str(out),
        ]
    )
    assert code == 0, out.read_text(encoding="utf-8") if out.exists() else "no out"
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["evaluation_mode"] == "gold_scored"
    assert payload["benchmark_summary"] is not None
    assert all(r["evaluation_mode"] == "gold_scored" for r in payload["runs"])
    assert all(r["run_config"]["gold_accessed_during_online_execution"] is False for r in payload["runs"])


def test_input_agent_modes_separated(rs, capsys):
    code = rs.main(
        [
            "--scenario",
            "Electrical fire with unknown power status.",
            "--input-llm-mode",
            "mock",
            "--agent-llm-mode",
            "off",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_config"]["input_llm_mode"] == "mock"
    assert payload["run_config"]["agent_llm_mode"] == "off"
    assert payload["run_config"]["provider_llm_call_count"] == 0
    assert payload["run_config"]["paid_api_used"] is False
    assert payload["run_config"]["paid_api_requested"] is False


def test_causal_method_disable_verification(rs, capsys):
    code = rs.main(
        [
            "--scenario",
            "Electrical fire with heavy smoke.",
            "--method",
            "causal_no_dynamic_state_layer",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_config"]["causal_claim"] is True
    assert payload["run_config"]["reexecution"] is True
    assert payload["run_config"]["disable_verification"]["passed"] is True
    assert payload["run_config"]["disable_verification"]["observed_call_count"] == 0


def test_subprocess_cli_smoke():
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/run_scenario.py",
            "--scenario",
            "Electrical fire with heavy smoke in a mall utility room.",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["schema_version"] == "fireagent-scenario-run-v1"


def test_latency_ms_not_always_zero(rs, capsys):
    code = rs.main(
        [
            "--scenario",
            "Electrical fire with heavy smoke in a mall utility room.",
            "--output-format",
            "json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    latency = float(payload["canonical_prediction"]["runtime"]["latency_ms"])
    assert latency > 0.0
    assert payload["run_config"]["resource_bundle_id"]
    assert payload["run_config"]["runtime_config_id"]
    assert isinstance(payload["run_config"].get("module_latency_ms"), dict)
    assert float(payload["run_config"].get("resource_load_latency_ms") or 0.0) >= 0.0
    assert payload["run_config"]["dynamic_state_source"] == "none"
