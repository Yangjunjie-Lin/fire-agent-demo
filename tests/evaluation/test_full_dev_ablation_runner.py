import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/evaluation/espc/run_espc_ablations.py"


def test_runner_help_declares_full_default_and_explicit_smoke_limit():
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"], cwd=ROOT, capture_output=True, text=True, check=True)
    assert "--case-limit" in result.stdout
    assert "--smoke-case-limit" in result.stdout


def test_runner_executes_explicit_one_case_smoke(tmp_path):
    output = tmp_path / "smoke.json"
    result = subprocess.run([
        sys.executable, str(SCRIPT), "--mode", "smoke", "--smoke-case-limit", "1",
        "--methods", "4a_4b_4c", "--output", str(output),
        "--implemented-output", str(tmp_path / "implemented.json"),
        "--unimplemented-output", str(tmp_path / "unimplemented.json"),
        "--statistics-output", str(tmp_path / "stats.json"),
        "--checkpoint", str(tmp_path / "checkpoint.json"),
    ], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    payload = __import__("json").loads(output.read_text(encoding="utf-8"))
    assert payload["case_count"] == 1
    assert payload["full_split_requested"] is False
    assert payload["sample_status"] == "insufficient_sample"
