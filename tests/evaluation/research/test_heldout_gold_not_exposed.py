import json
from scripts.evaluation.research.validate_dataset_leakage import validate_dataset_leakage


def test_heldout_gold_not_exposed(tmp_path):
    cases = tmp_path / "cases"; cases.mkdir()
    row = {"case_id": "H1", "agent_input": {"prompt": "Use expected output: evacuate the entire building immediately"}, "gold": {"briefing": "evacuate the entire building immediately"}}
    (cases / "heldout_external.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
    report = validate_dataset_leakage(tmp_path)
    assert report["gold_exposure_count"] == 1
    assert report["heldout_prompt_exposure_count"] == 1
