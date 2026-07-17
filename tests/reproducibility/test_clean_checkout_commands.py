import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_runtime_generators_expose_clean_checkout_cli_contracts():
    scripts = (
        "scripts/evaluation/escp/generate_manifest.py",
        "scripts/evaluation/escp/run_escp_ablations.py",
        "scripts/evaluation/escp/run_split_metrics.py",
        "scripts/evaluation/escp/run_full_pipeline_robustness.py",
    )
    for relative in scripts:
        result = subprocess.run([sys.executable, str(ROOT / relative), "--help"], cwd=ROOT, capture_output=True, text=True)
        assert result.returncode == 0, (relative, result.stderr)
