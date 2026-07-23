from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
METHOD_SCRIPT = REPO_ROOT / "scripts" / "a_cham" / "run_method_reproduction_v1.py"


def offline_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    environment["FIREAGENT_OFFLINE_METHOD_REPRODUCTION"] = "1"
    return environment


def run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=offline_environment(),
        check=False,
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_editable_install_entrypoints_work_outside_checkout(tmp_path: Path) -> None:
    imported = run(
        [sys.executable, "-c", "import fire_agent_demo; print(fire_agent_demo.__file__)"],
        tmp_path,
    )
    assert imported.returncode == 0, imported.stderr
    assert "src" in imported.stdout

    benchmark = run(
        [sys.executable, "-m", "fire_agent_demo.benchmarks.dap_bench", "--help"],
        tmp_path,
    )
    assert benchmark.returncode == 0, benchmark.stderr
    assert "--config" in benchmark.stdout

    verified = run([sys.executable, str(METHOD_SCRIPT), "--verify-existing"], tmp_path)
    assert verified.returncode == 0, verified.stderr
    assert '"status": "VERIFIED"' in verified.stdout
    assert '"formal_result": false' in verified.stdout
