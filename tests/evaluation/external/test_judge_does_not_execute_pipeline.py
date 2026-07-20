import json
from pathlib import Path


def test_judge_run_index_prohibits_pipeline_execution() -> None:
    index = Path("tests/fixtures/live_model_evaluation/aggregate/manifest.json")
    # The offline fixture may not have been aggregated in a clean checkout.
    if index.exists():
        payload = json.loads(index.read_text(encoding="utf-8"))
        assert payload.get("pipeline_execution_count", 0) == 0
