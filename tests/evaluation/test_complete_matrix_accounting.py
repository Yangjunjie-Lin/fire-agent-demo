import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/evaluation/escp/run_escp_ablations.py"
MERGER = ROOT / "scripts/evaluation/escp/merge_ablation_checkpoints.py"


def test_subset_runner_reports_expected_completed_failed_accounting(tmp_path):
    output = tmp_path / "matrix.json"
    result = subprocess.run([
        sys.executable, str(SCRIPT), "--mode", "smoke", "--smoke-case-limit", "1",
        "--methods", "no_review_status_filter", "--output", str(output),
        "--implemented-output", str(tmp_path / "implemented.json"),
        "--unimplemented-output", str(tmp_path / "unimplemented.json"),
        "--statistics-output", str(tmp_path / "stats.json"),
        "--failures-output", str(tmp_path / "failures.json"),
        "--checkpoint", str(tmp_path / "checkpoint.json"),
    ], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["method_count"] == 1
    assert payload["expected_run_count"] == 1
    assert payload["completed_run_count"] == 1
    assert payload["failed_run_count"] == 0
    assert payload["method_matrix_status"] == "partial_explicit_method_selection"
    assert payload["rows"][0]["stage_switch_verified"] is True
    assert payload["missing_index_fingerprint_count"] == 0
    assert payload["rows"][0]["index_fingerprints"]


def test_checkpoint_merger_rejects_missing_partition_rows(tmp_path):
    case = json.loads(
        (ROOT / "benchmarks/fireagent_bench_v1/cases/dev.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()[0]
    )
    checkpoint = tmp_path / "partial.json"
    checkpoint.write_text(json.dumps({
        "case_set_hash": __import__("hashlib").sha256(
            json.dumps([case["case_id"]], sort_keys=True, default=str).encode()
        ).hexdigest(),
        "rows": [{
            "run_key": f"4a_4b_4c:{case['case_id']}",
            "method_id": "4a_4b_4c",
            "case_id": case["case_id"],
        }],
    }), encoding="utf-8")
    result = subprocess.run([
        sys.executable, str(MERGER), "--inputs", str(checkpoint),
        "--output", str(tmp_path / "merged.json"), "--case-limit", "1",
        "--methods", "4a_4b_4c", "no_graph",
    ], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode != 0
    assert '"missing_count": 1' in result.stderr
