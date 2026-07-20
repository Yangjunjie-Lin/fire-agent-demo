from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema.exceptions import ValidationError

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import import_external_baseline
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.case_builder import normalize_case
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.config import (
    build_effective_config,
    config_sha256,
    load_config,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.contracts import ContractError
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io import read_json, read_jsonl, write_jsonl
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.metrics import (
    get_metric_definition,
    rubric_hashes,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.models import MetricResult
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.mock_judge import (
    MockEvaluation,
    MockRateLimitError,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import (
    JudgeCache,
    _cache_key,
    _evaluate_metric,
    run_evaluation,
)


REPO_ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.parametrize(
    ("ci_environment", "expected_branch"),
    [
        (
            {"GITHUB_HEAD_REF": "evaluation/deepeval-external-v1"},
            "evaluation/deepeval-external-v1",
        ),
        ({"GITHUB_REF_NAME": "123/merge"}, "123/merge"),
        ({}, "detached@0123456789ab"),
    ],
)
def test_git_state_has_stable_branch_identity_for_detached_checkout(
    tmp_path, monkeypatch, ci_environment, expected_branch
) -> None:
    import fire_agent_demo.control_planes.evaluation.external.deepeval_v1.io as io

    for name in (
        "GITHUB_HEAD_REF",
        "GITHUB_REF_NAME",
        "CI_COMMIT_REF_NAME",
        "BRANCH_NAME",
    ):
        monkeypatch.delenv(name, raising=False)
    for name, value in ci_environment.items():
        monkeypatch.setenv(name, value)

    def fake_run(command, **kwargs):
        del kwargs
        arguments = command[1:]
        if arguments == ["rev-parse", "HEAD"]:
            return SimpleNamespace(stdout="0123456789abcdef0123456789abcdef01234567\n")
        if arguments == ["branch", "--show-current"]:
            return SimpleNamespace(stdout="\n")
        if arguments == ["status", "--porcelain"]:
            return SimpleNamespace(stdout="\n")
        raise AssertionError(f"unexpected Git command: {arguments}")

    monkeypatch.setattr(io.subprocess, "run", fake_run)
    state = io.git_state(tmp_path)
    assert state["git_branch"] == expected_branch
    assert state["worktree_clean"] is True


def _config(tmp_path, *, top_k: int = 5) -> dict:
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config["outputs"]["root"] = str(tmp_path / "outputs")
    config["retrieval"]["max_contexts"] = top_k
    return build_effective_config(config)


def _run(tmp_path, canonical_case, prediction, config):
    cases_path = tmp_path / "cases.jsonl"
    predictions_path = tmp_path / "predictions.jsonl"
    write_jsonl(cases_path, [canonical_case])
    write_jsonl(predictions_path, [prediction])
    return run_evaluation(
        cases=[canonical_case],
        predictions=[prediction],
        config=config,
        cases_path=cases_path,
        predictions_path=predictions_path,
        repo_root=REPO_ROOT,
        profile="output",
        run_id="hardening_run",
    )


def _contexts(count: int) -> list[dict]:
    return [
        {"text": f"context {index}", "rank": index, "source_id": None, "chunk_id": None, "score": None}
        for index in range(1, count + 1)
    ]


def test_runner_rejects_context_above_frozen_top_k(
    tmp_path, canonical_case, external_prediction
) -> None:
    prediction = copy.deepcopy(external_prediction)
    prediction["retrieval_context"] = _contexts(6)
    with pytest.raises(ContractError, match="exceeds frozen top-k=5"):
        _run(tmp_path, canonical_case, prediction, _config(tmp_path, top_k=5))


def test_runner_accepts_exact_top_k_and_records_actual_max(
    tmp_path, canonical_case, external_prediction
) -> None:
    prediction = copy.deepcopy(external_prediction)
    prediction["retrieval_context"] = _contexts(5)
    run_dir, _ = _run(tmp_path, canonical_case, prediction, _config(tmp_path, top_k=5))
    manifest = read_json(run_dir / "manifest.json")
    assert manifest["actual_max_retrieval_context_count"] == 5
    assert manifest["actual_max_retrieval_context_count"] <= manifest["retrieval_top_k"]


def test_importer_assigns_missing_ranks_and_rejects_duplicate_explicit_ranks(tmp_path) -> None:
    source = tmp_path / "baseline.json"
    source.write_text(
        json.dumps(
            [
                {
                    "case_id": "CASE_001",
                    "actual_output": "answer",
                    "retrieval_context": [{"text": "one"}, {"text": "two"}],
                }
            ]
        ),
        encoding="utf-8",
    )
    predictions, _ = import_external_baseline(
        source, system_name="baseline", known_case_ids={"CASE_001"}
    )
    assert [item["rank"] for item in predictions[0]["retrieval_context"]] == [1, 2]
    source.write_text(
        json.dumps(
            [
                {
                    "case_id": "CASE_001",
                    "actual_output": "answer",
                    "retrieval_context": [
                        {"text": "one", "rank": 1},
                        {"text": "two", "rank": 1},
                    ],
                }
            ]
        ),
        encoding="utf-8",
    )
    with pytest.raises(ContractError, match="unique and strictly increasing"):
        import_external_baseline(source, system_name="baseline", known_case_ids={"CASE_001"})


@pytest.mark.parametrize(
    "contexts, message",
    [
        ([{"text": "one", "rank": 0}], "positive integer"),
        ([{"text": "one", "rank": "1"}], "positive integer"),
        (
            [{"text": "one", "rank": 2}, {"text": "two", "rank": 1}],
            "strictly increasing",
        ),
    ],
)
def test_importer_rejects_other_invalid_explicit_ranks(tmp_path, contexts, message) -> None:
    source = tmp_path / "invalid_rank.json"
    source.write_text(
        json.dumps(
            [{"case_id": "CASE_001", "actual_output": "answer", "retrieval_context": contexts}]
        ),
        encoding="utf-8",
    )
    with pytest.raises(ContractError, match=message):
        import_external_baseline(source, system_name="baseline", known_case_ids={"CASE_001"})


class _TransientJudge:
    adapter = "mock"
    provider_id = "mock"

    def __init__(self) -> None:
        self.calls = 0

    def get_model_name(self) -> str:
        return "mock-judge-v1"

    def evaluate(self, metric_id, test_case, *, attempt=1):
        del metric_id, test_case, attempt
        self.calls += 1
        if self.calls == 1:
            raise MockRateLimitError("transient rate limit")
        return MockEvaluation(0.8, "recovered")


class _AlwaysRetryableJudge(_TransientJudge):
    def evaluate(self, metric_id, test_case, *, attempt=1):
        del metric_id, test_case, attempt
        self.calls += 1
        raise MockRateLimitError("transient rate limit")


def test_evaluator_retry_budget_two_means_exactly_three_attempts(
    tmp_path,
    canonical_case,
    external_prediction,
) -> None:
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config["judge"]["max_retries"] = 2
    config = build_effective_config(config)
    judge = _AlwaysRetryableJudge()
    failures: list[dict] = []

    result = _evaluate_metric(
        "answer_relevancy",
        case=normalize_case(canonical_case),
        prediction=external_prediction,
        judge=judge,
        config=config,
        repetitions=1,
        cache=JudgeCache(tmp_path / "cache.json", enabled=False, refresh=False),
        failures=failures,
    )

    assert result["status"] == "judge_error"
    assert judge.calls == 3
    assert [item["attempt"] for item in failures] == [1, 2, 3]


def test_judge_error_is_not_cached_and_completed_result_is_cached(
    tmp_path, canonical_case, external_prediction
) -> None:
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config["judge"]["max_retries"] = 0
    config = build_effective_config(config)
    cache = JudgeCache(tmp_path / "cache.json", enabled=True, refresh=False)
    judge = _TransientJudge()
    case = normalize_case(canonical_case)
    failures: list[dict] = []
    first = _evaluate_metric(
        "answer_relevancy",
        case=case,
        prediction=external_prediction,
        judge=judge,
        config=config,
        repetitions=1,
        cache=cache,
        failures=failures,
    )
    assert first["status"] == "judge_error"
    assert cache.values == {}
    second = _evaluate_metric(
        "answer_relevancy",
        case=case,
        prediction=external_prediction,
        judge=judge,
        config=config,
        repetitions=1,
        cache=cache,
        failures=failures,
    )
    assert second["status"] == "completed"
    assert judge.calls == 2
    third = _evaluate_metric(
        "answer_relevancy",
        case=case,
        prediction=external_prediction,
        judge=judge,
        config=config,
        repetitions=1,
        cache=cache,
        failures=failures,
    )
    assert third == second
    assert judge.calls == 2
    assert cache.misses == 2
    assert cache.hits == 1


def test_cache_identity_changes_with_effective_config_and_top_k(tmp_path) -> None:
    payload = {
        "input": "input",
        "actual_output": "output",
        "expected_output": "expected",
        "retrieval_context": ["context"],
    }
    first = _config(tmp_path / "a", top_k=5)
    second = _config(tmp_path / "b", top_k=6)
    first_key = _cache_key(
        "answer_relevancy",
        payload,
        judge_adapter="mock",
        judge_provider_id="mock",
        judge_model="mock-judge-v1",
        judge_config_sha=config_sha256(first),
        rubric_sha=None,
    )
    second_key = _cache_key(
        "answer_relevancy",
        payload,
        judge_adapter="mock",
        judge_provider_id="mock",
        judge_model="mock-judge-v1",
        judge_config_sha=config_sha256(second),
        rubric_sha=None,
    )
    assert first_key != second_key


def test_manifest_uses_effective_judge_identity_without_network(
    tmp_path, canonical_case, external_prediction, monkeypatch
) -> None:
    import fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner as runner

    class IdentityJudge:
        adapter = "openai_compatible"
        provider_id = "fixture-provider"

        def get_model_name(self):
            return "fixture-model"

    def fixed_metric(metric_id, **kwargs):
        del kwargs
        definition = get_metric_definition(metric_id)
        return MetricResult(
            metric_id,
            definition.display_name,
            definition.origin,
            0.8,
            0.7,
            True,
            True,
            "completed",
            "offline identity test",
            [0.8],
            {
                "mean": 0.8,
                "median": 0.8,
                "min": 0.8,
                "max": 0.8,
                "standard_deviation": 0.0,
                "pass_agreement": 1.0,
            },
            False,
            rubric_hashes().get(metric_id),
        ).to_dict()

    monkeypatch.setattr(runner, "create_judge", lambda config: IdentityJudge())
    monkeypatch.setattr(runner, "_evaluate_metric", fixed_metric)
    original = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    original_sha = original["original_config_sha256"]
    original["outputs"]["root"] = str(tmp_path / "outputs")
    effective = build_effective_config(
        original,
        judge_adapter="openai_compatible",
        judge_provider_id="fixture-provider",
        judge_model="fixture-model",
    )
    run_dir, _ = _run(tmp_path, canonical_case, external_prediction, effective)
    manifest = read_json(run_dir / "manifest.json")
    result = read_jsonl(run_dir / "per_case_results.jsonl")[0]
    assert manifest["judge_adapter"] == "openai_compatible"
    assert manifest["judge_provider_id"] == "fixture-provider"
    assert manifest["judge_provider"] == "fixture-provider"
    assert manifest["judge_model"] == "fixture-model"
    assert manifest["judge_config"]["adapter"] == "openai_compatible"
    assert manifest["judge_config"]["provider_id"] == "fixture-provider"
    assert manifest["judge_config"]["model"] == "fixture-model"
    assert manifest["effective_config_sha256"] != original_sha
    assert manifest["judge_config_sha256"] == effective["effective_config_sha256"]
    assert result["judge"]["config_sha256"] == effective["effective_config_sha256"]


def test_schema_failure_writes_failed_manifest_without_completed_report(
    tmp_path, canonical_case, external_prediction, monkeypatch
) -> None:
    import fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner as runner

    monkeypatch.setattr(
        runner,
        "_evaluate_metric",
        lambda metric_id, **kwargs: {"metric_id": metric_id},
    )
    config = _config(tmp_path)
    with pytest.raises(ValidationError):
        _run(tmp_path, canonical_case, external_prediction, config)
    run_dir = tmp_path / "outputs/runs/hardening_run"
    manifest = read_json(run_dir / "manifest.json")
    assert manifest["run_status"] == "failed"
    assert manifest["schema_validation_passed"] is False
    assert manifest["formal_run_valid"] is False
    assert not (run_dir / "report.md").exists()
