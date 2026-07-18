"""Integration checks that genuinely require the frozen DeepEval package."""

from __future__ import annotations

from pathlib import Path

import pytest

deepeval = pytest.importorskip("deepeval", reason="optional DeepEval integration dependency")

from deepeval.models import DeepEvalBaseLLM
from deepeval.test_case import LLMTestCase

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.case_builder import (
    build_deepeval_test_case,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.config import (
    build_effective_config,
    load_config,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.metrics import instantiate_metric
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.openai_compatible_judge import (
    OpenAICompatibleJudge,
)


REPO_ROOT = Path(__file__).resolve().parents[4]


def test_frozen_deepeval_version() -> None:
    assert deepeval.__version__ == "4.1.0"


def test_official_and_geval_metrics_instantiate(monkeypatch) -> None:
    monkeypatch.setenv("DEEPEVAL_JUDGE_API_KEY", "fixture-key-never-sent")
    config = load_config(REPO_ROOT / "tests/fixtures/deepeval_external/mock_config.yaml")
    config = build_effective_config(
        config,
        judge_adapter="openai_compatible",
        judge_provider_id="fixture-provider",
        judge_model="fixture-model",
    )
    judge = OpenAICompatibleJudge(config["judge"])
    assert isinstance(judge, DeepEvalBaseLLM)
    assert judge.get_model_name() == "fixture-model"
    assert instantiate_metric("answer_relevancy", judge, config).__class__.__name__ == "AnswerRelevancyMetric"
    assert instantiate_metric("emergency_correctness", judge, config).__class__.__name__ == "GEval"


def test_llm_test_case_construction(canonical_case, external_prediction) -> None:
    from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.case_builder import normalize_case

    test_case = build_deepeval_test_case(normalize_case(canonical_case), external_prediction)
    assert isinstance(test_case, LLMTestCase)
    assert test_case.actual_output == external_prediction["actual_output"]
