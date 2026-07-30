import json
from scripts.evaluation.research.validate_dataset_leakage import validate_dataset_leakage


def test_split_leakage_detection(tmp_path):
    cases = tmp_path / "cases"; cases.mkdir()
    row = {"case_id": "A", "agent_input": {"prompt": "electrical cabinet smoke"}}
    (cases / "development.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    row["case_id"] = "B"
    (cases / "heldout_external.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    assert validate_dataset_leakage(tmp_path)["exact_duplicate_count"] == 1
