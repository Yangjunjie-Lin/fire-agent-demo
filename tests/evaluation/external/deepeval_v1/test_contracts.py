from __future__ import annotations

import copy

import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.contracts import (
    ContractError,
    comparison_level,
    validate_external_prediction,
    validate_prediction_set,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import _safe_error_message


def test_external_prediction_valid(external_prediction: dict) -> None:
    assert validate_external_prediction(external_prediction) is external_prediction
    assert comparison_level(external_prediction) == "structured"


@pytest.mark.parametrize("field", ["schema_version", "case_id", "system_name", "actual_output"])
def test_missing_required_fields_rejected(external_prediction: dict, field: str) -> None:
    item = copy.deepcopy(external_prediction)
    item.pop(field)
    with pytest.raises(ContractError):
        validate_external_prediction(item)


def test_duplicate_and_unknown_cases_rejected(external_prediction: dict) -> None:
    with pytest.raises(ContractError, match="duplicate"):
        validate_prediction_set([external_prediction, copy.deepcopy(external_prediction)])
    with pytest.raises(ContractError, match="unknown case_id"):
        validate_external_prediction(external_prediction, known_case_ids={"OTHER"})


def test_invalid_retrieval_rank_rejected(external_prediction: dict) -> None:
    item = copy.deepcopy(external_prediction)
    item["retrieval_context"][0]["rank"] = 0
    with pytest.raises(ContractError, match="positive integer"):
        validate_external_prediction(item)


def test_unknown_schema_version_rejected(external_prediction: dict) -> None:
    item = copy.deepcopy(external_prediction)
    item["schema_version"] = "future-version"
    with pytest.raises(ContractError, match="unknown schema_version"):
        validate_external_prediction(item)


def test_error_message_redacts_secret_and_url_query(monkeypatch) -> None:
    monkeypatch.setenv("DEEPEVAL_JUDGE_API_KEY", "super-secret-fixture")
    message = _safe_error_message(
        RuntimeError(
            "api_key=super-secret-fixture at https://judge.example/v1?authorization=secret"
        )
    )
    assert "super-secret-fixture" not in message
    assert "authorization=secret" not in message
    assert "[REDACTED]" in message
