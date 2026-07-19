import json

import pytest

from scripts.evaluation.external.deepeval.evaluation import run_deepeval_core as frozen_runner


def test_frozen_prediction_fixture_contains_hashes_not_raw_prompt_or_response() -> None:
    from pathlib import Path

    path = Path("tests/fixtures/live_model_evaluation/predictions/fixture_run/predictions.jsonl")
    row = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert "raw_prompt" not in row
    assert "raw_response" not in row
    assert row["real_world_execution_allowed"] is False


def _write_minimal_frozen_inputs(tmp_path, *, agent_provider_id: str):
    cases = tmp_path / "cases.jsonl"
    predictions = tmp_path / "predictions.jsonl"
    cases.write_text(json.dumps({"case_id": "c1"}) + "\n", encoding="utf-8")
    predictions.write_text(
        json.dumps(
            {
                "model": "agent-model",
                "variant": "medium",
                "repetition": 1,
                "agent_provider_id": agent_provider_id,
                "external_prediction": {"case_id": "c1"},
            }
        )
        + "\n",
        encoding="utf-8",
    )
    return cases, predictions


def test_frozen_judge_rejects_shared_agent_provider_id(tmp_path) -> None:
    cases, predictions = _write_minimal_frozen_inputs(
        tmp_path, agent_provider_id="shared-provider"
    )
    with pytest.raises(ValueError, match="provider_id values must remain isolated"):
        frozen_runner.run_frozen_deepeval(
            cases_path=cases,
            predictions_path=predictions,
            config_path="configs/evaluation/deepeval_live_judge_v1.yaml",
            profile="common",
            judge_adapter="openai_compatible",
            judge_provider_id="shared-provider",
            judge_model="judge-model",
            dry_run=True,
        )


def test_frozen_judge_dry_run_needs_no_credentials_and_writes_budget_plan(
    tmp_path, monkeypatch
) -> None:
    cases, predictions = _write_minimal_frozen_inputs(
        tmp_path, agent_provider_id="agent-provider"
    )
    output_root = tmp_path / "outputs"
    monkeypatch.setattr(frozen_runner, "DEFAULT_OUTPUT_ROOT", output_root)

    completed = frozen_runner.run_frozen_deepeval(
        cases_path=cases,
        predictions_path=predictions,
        config_path="configs/evaluation/deepeval_live_judge_v1.yaml",
        profile="common",
        judge_adapter="openai_compatible",
        judge_provider_id="judge-provider",
        judge_model="judge-model",
        dry_run=True,
        max_requests=7,
        max_total_tokens=4096,
    )

    assert completed == []
    plan = json.loads(
        (output_root / "manifests/deepeval_plan.json").read_text(encoding="utf-8")
    )
    assert plan["dry_run"] is True
    assert plan["pipeline_execution_count"] == 0
    assert plan["prediction_mutation_count"] == 0
    assert plan["budget"]["max_requests"] == 7
