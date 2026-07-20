import json
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.calibration import calibrate


def test_calibration_absent_is_na(tmp_path):
    results = tmp_path / "results.jsonl"; labels = tmp_path / "labels.jsonl"; output = tmp_path / "report.json"
    results.write_text("", encoding="utf-8"); labels.write_text("", encoding="utf-8")
    report = calibrate(results, labels, output)
    assert report["calibration_status"] == "not_available"
    assert report["calibration_mae"] is None
    assert json.loads(output.read_text())["calibration_pair_count"] == 0
