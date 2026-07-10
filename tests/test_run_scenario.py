"""Unit tests for scripts/run_scenario.py canonical entrypoint."""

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
def run_scenario():
    return load_run_scenario()


def test_single_scenario_default_offline(run_scenario):
    code = run_scenario.main(
        [
            "--scenario",
            "购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
            "--pretty",
        ]
    )
    assert code == 0


def test_cli_rejects_multiple_inputs(run_scenario):
    code = run_scenario.main(
        ["--scenario", "a", "--dataset", "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"]
    )
    assert code == run_scenario.EXIT_CLI


def test_empty_scenario_fails(run_scenario):
    code = run_scenario.main(["--scenario", "   "])
    assert code == run_scenario.EXIT_CLI


def test_evaluate_without_gold_fails(run_scenario):
    code = run_scenario.main(["--scenario", "电气火灾", "--evaluate"])
    assert code == run_scenario.EXIT_CLI


def test_summary_only_omits_pipeline_trace(run_scenario, capsys):
    code = run_scenario.main(["--scenario", "地下配电室电气火灾，断电状态未知。"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["evaluation_mode"] == "inference_only"
    assert payload["evaluation"] is None
    assert payload["pipeline_trace"] is None
    assert payload["safety_boundary"]["real_world_execution_allowed"] is False
    assert payload["run_config"]["paid_api_used"] is False
    assert payload["run_config"]["input_llm_mode"] == "off"
    assert payload["run_config"]["agent_llm_mode"] == "off"
    assert "accuracy" not in json.dumps(payload)


def test_full_includes_trace(run_scenario, capsys):
    code = run_scenario.main(
        ["--scenario", "地下配电室电气火灾，断电状态未知。", "--full"]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert isinstance(payload.get("pipeline_trace"), dict)
    assert "pipeline_order" in payload["pipeline_trace"]


def test_dataset_batch_jsonl(run_scenario, tmp_path):
    out = tmp_path / "runs.jsonl"
    code = run_scenario.main(
        [
            "--dataset",
            str(REPO_ROOT / "benchmarks/fireagent_bench_v1/cases/test_public.jsonl"),
            "--limit",
            "2",
            "--output",
            str(out),
            "--output-format",
            "jsonl",
        ]
    )
    assert code == 0
    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == 2
    assert all(row["status"] == "ok" for row in lines)
    assert all(row["evaluation"] is None for row in lines)


def test_dynamic_state_json(run_scenario, tmp_path, capsys):
    dyn = tmp_path / "dyn.json"
    dyn.write_text(json.dumps({"power_status": "unknown", "smoke_level": "high"}), encoding="utf-8")
    code = run_scenario.main(
        [
            "--scenario",
            "地下配电室发生电气火灾，断电状态未知。",
            "--dynamic-state-json",
            str(dyn),
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_config"]["dynamic_state_source"] == "provided"
    assert payload["run_config"]["dynamic_state_present"] is True
    assert payload["run_config"]["dynamic_state_sha256"]


def test_input_agent_llm_modes_separated(run_scenario, capsys):
    code = run_scenario.main(
        [
            "--scenario",
            "地下配电室发生电气火灾，断电状态未知。",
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


def test_method_id_recorded(run_scenario, capsys):
    code = run_scenario.main(["--scenario", "电气火灾测试", "--method", "full_system"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["run_config"]["method_id"] == "full_system"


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
