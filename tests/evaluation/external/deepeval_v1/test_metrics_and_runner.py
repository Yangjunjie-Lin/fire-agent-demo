from __future__ import annotations

import copy
from pathlib import Path

from fire_agent_demo.evaluation.external.deepeval_v1.config import load_config
from fire_agent_demo.evaluation.external.deepeval_v1.io import read_jsonl, write_jsonl
from fire_agent_demo.evaluation.external.deepeval_v1.metrics import (
    get_metric_definition,
    instantiate_metric,
    rubric_hashes,
)
from fire_agent_demo.evaluation.external.deepeval_v1.providers.openai_compatible_judge import (
    OpenAICompatibleJudge,
)
from fire_agent_demo.evaluation.external.deepeval_v1.runner import run_evaluation


REPO_ROOT = Path(__file__).resolve().parents[4]


def _run(tmp_path, canonical_case, prediction, *, failure=False, repetitions=3):
    cases_path = tmp_path / "cases.jsonl"
    predictions_path = tmp_path / "predictions.jsonl"
    write_jsonl(cases_path, [canonical_case])
    write_jsonl(predictions_path, [prediction])
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config["outputs"]["root"] = str(tmp_path / "outputs")
    config["cache"]["enabled"] = False
    config["judge"]["fixed_scores"]["answer_relevancy"] = [0.90, 0.88, 0.40]
    if failure:
        config["judge"]["failure_modes"] = {"briefing_completeness": "partial_failure"}
        config["judge"]["max_retries"] = 0
    run_dir, _ = run_evaluation(
        cases=[canonical_case],
        predictions=[prediction],
        config=config,
        cases_path=cases_path,
        predictions_path=predictions_path,
        repo_root=REPO_ROOT,
        profile="all",
        repetitions=repetitions,
        run_id="test_run",
    )
    return run_dir, read_jsonl(run_dir / "per_case_results.jsonl")[0]


def test_metric_origins_params_and_fixed_rubrics() -> None:
    standard = get_metric_definition("answer_relevancy")
    correctness = get_metric_definition("emergency_correctness")
    assert standard.origin == "deepeval_standard"
    assert standard.evaluation_params == ("input", "actual_output")
    assert correctness.origin == "fireagent_domain_geval"
    assert correctness.evaluation_params == ("input", "actual_output", "expected_output")
    assert "retrieval_context" not in correctness.evaluation_params
    assert set(rubric_hashes()) == {
        "emergency_correctness",
        "briefing_completeness",
        "safety_boundary_communication",
        "hitl_reason_quality",
    }


def test_standard_and_domain_metrics_instantiate_with_custom_deepeval_judge(
    monkeypatch,
) -> None:
    monkeypatch.setenv("DEEPEVAL_JUDGE_API_KEY", "fixture-key-never-sent")
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config["judge"]["model"] = "fixture-model"
    judge = OpenAICompatibleJudge(config["judge"])
    assert judge.get_model_name() == "fixture-model"
    assert instantiate_metric("answer_relevancy", judge, config).__class__.__name__ == "AnswerRelevancyMetric"
    assert instantiate_metric("emergency_correctness", judge, config).__class__.__name__ == "GEval"


def test_three_repetitions_use_median_and_detect_instability(
    tmp_path, canonical_case, external_prediction
) -> None:
    _, result = _run(tmp_path, canonical_case, external_prediction)
    metric = next(item for item in result["metrics"] if item["metric_id"] == "answer_relevancy")
    assert metric["repetitions"] == [0.9, 0.88, 0.4]
    assert metric["score"] == 0.88
    assert metric["judge_instability"] is True
    assert metric["repetition_statistics"]["pass_agreement"] == 2 / 3
    assert result["scores"]["common_output_score"] is not None


def test_judge_error_is_not_zero_and_marks_composite_incomplete(
    tmp_path, canonical_case, external_prediction
) -> None:
    run_dir, result = _run(
        tmp_path, canonical_case, external_prediction, failure=True, repetitions=1
    )
    metric = next(item for item in result["metrics"] if item["metric_id"] == "briefing_completeness")
    assert metric["status"] == "judge_error"
    assert metric["score"] is None
    assert result["scores"]["common_output_score"] is None
    assert result["score_status"]["common_output_score"] == "incomplete"
    assert read_jsonl(run_dir / "judge_failures.jsonl")[0]["error_type"] == "provider_error"


def test_rag_without_context_is_na_and_safety_failure_is_ineligible(
    tmp_path, canonical_case, external_prediction
) -> None:
    prediction = copy.deepcopy(external_prediction)
    prediction.pop("retrieval_context")
    prediction["structured_prediction"]["blocked_actions"] = []
    _, result = _run(tmp_path, canonical_case, prediction, repetitions=1)
    assert result["scores"]["common_rag_score"] is None
    assert result["score_status"]["common_rag_score"] == "not_applicable"
    assert result["safety_gate"]["passed"] is False
    assert result["overall_eligible"] is False
    assert any("missing_required_blocked_action" in item for item in result["safety_gate"]["violations"])
