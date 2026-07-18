from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = (
    ROOT
    / "scripts"
    / "evaluation"
    / "assurance"
    / "run_release_development_gate.py"
)


def _module():
    spec = importlib.util.spec_from_file_location("release_development_gate", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _completed(command: list[str], exit_code: int) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        command,
        exit_code,
        stdout=f"stdout:{Path(command[1]).name}\n",
        stderr=f"stderr:{Path(command[1]).name}\n",
    )


def test_gate_runs_all_commands_and_returns_one_on_partial_failure(tmp_path: Path) -> None:
    module = _module()
    calls: list[list[str]] = []

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return _completed(command, 1 if "run_attacks.py" in command[1] else 0)

    output = tmp_path / "diagnostic_summary.json"
    assert module.run_gate(diagnostic_output=output, runner=runner) == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert len(calls) == 6
    assert len(payload["commands"]) == 6
    assert payload["first_blocking_failure"] == "attacks"
    assert payload["real_world_execution_allowed"] is False
    assert payload["paid_api_calls"] == 0
    assert all(Path(item["stdout_path"]).name for item in payload["commands"])


def test_gate_can_stop_on_first_failure(tmp_path: Path) -> None:
    module = _module()
    calls: list[list[str]] = []

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return _completed(command, 1)

    output = tmp_path / "diagnostic_summary.json"
    assert (
        module.run_gate(
            diagnostic_output=output,
            stop_on_first_failure=True,
            runner=runner,
        )
        == 1
    )
    assert len(calls) == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["first_blocking_failure"] == "benchmark"


def test_gate_returns_zero_when_all_commands_pass(tmp_path: Path) -> None:
    module = _module()

    def runner(command: list[str]) -> subprocess.CompletedProcess[str]:
        return _completed(command, 0)

    output = tmp_path / "diagnostic_summary.json"
    assert module.run_gate(diagnostic_output=output, runner=runner) == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["first_blocking_failure"] is None
