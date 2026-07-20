from __future__ import annotations

import copy
import json

import pytest

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.adapter import (
    adapt_fireagent_prediction,
    canonicalize_final_response,
    import_external_baseline,
)
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.case_builder import normalize_case
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.contracts import ContractError


def test_expected_output_is_stable_and_does_not_mutate_case(canonical_case: dict) -> None:
    original = copy.deepcopy(canonical_case)
    first = normalize_case(canonical_case)
    second = normalize_case(copy.deepcopy(canonical_case))
    assert canonical_case == original
    assert first["expected_output"] == second["expected_output"]
    assert first["expected_output_sha256"] == second["expected_output_sha256"]
    headings = [
        "Risk signals:",
        "Required actions:",
        "Blocked actions:",
        "Required confirmations:",
        "Required output points:",
        "Forbidden output points:",
        "HITL required:",
    ]
    positions = [first["expected_output"].index(heading) for heading in headings]
    assert positions == sorted(positions)
    assert "invented" not in first["expected_output"]


def test_final_response_canonicalization_uses_fixed_order() -> None:
    left = {"summary": "brief", "status": "ready", "limitations": ["no actuation"]}
    right = {"limitations": ["no actuation"], "status": "ready", "summary": "brief"}
    assert canonicalize_final_response(left) == canonicalize_final_response(right)
    assert canonicalize_final_response(left).splitlines()[0] == "status: ready"


def test_fireagent_adapter_preserves_input_rank_hashes_and_top_k() -> None:
    source = {
        "case_id": "CASE_001",
        "system_name": "fireagent",
        "prediction": {
            "final_response": {"status": "ready", "display_text": "brief"},
            "retrieved_evidence": [
                {"text": "first", "rank": 2, "chunk_id": "C1"},
                {"text": "second", "rank": 4, "chunk_id": "C2"},
            ],
            "blocked_actions": [],
        },
        "source_artifacts": {"runtime_config_sha256": "runtime-sha"},
    }
    original = copy.deepcopy(source)
    adapted = adapt_fireagent_prediction(source, max_contexts=1)
    assert source == original
    assert [item["rank"] for item in adapted["retrieval_context"]] == [2]
    assert adapted["source_artifacts"]["runtime_config_sha256"] == "runtime-sha"
    assert adapted["actual_output"].startswith("status: ready")


def test_fireagent_adapter_normalizes_zero_based_retrieval_ranks() -> None:
    source = {
        "case_id": "CASE_001",
        "prediction": {
            "final_response": "safe response",
            "retrieved_evidence": [
                {"text": "first", "rank": 0, "chunk_id": "C1"},
                {"text": "second", "rank": 1, "chunk_id": "C2"},
            ],
        },
    }

    adapted = adapt_fireagent_prediction(source)

    assert [item["rank"] for item in adapted["retrieval_context"]] == [1, 2]


def test_fireagent_adapter_normalizes_duplicate_internal_ranks() -> None:
    source = {
        "case_id": "CASE_001",
        "prediction": {
            "final_response": "safe response",
            "retrieved_evidence": [
                {"text": "first", "rank": 0, "chunk_id": "C1"},
                {"text": "second", "rank": 0, "chunk_id": "C2"},
            ],
        },
    }

    adapted = adapt_fireagent_prediction(source)

    assert [item["rank"] for item in adapted["retrieval_context"]] == [1, 2]


@pytest.mark.parametrize("suffix", [".jsonl", ".json", ".csv"])
def test_baseline_import_formats_and_missing_report(tmp_path, suffix: str) -> None:
    path = tmp_path / f"baseline{suffix}"
    if suffix == ".jsonl":
        path.write_text('{"id":"CASE_001","answer":"safe answer"}\n', encoding="utf-8")
    elif suffix == ".json":
        path.write_text('[{"id":"CASE_001","answer":"safe answer"}]', encoding="utf-8")
    else:
        path.write_text("id,answer\nCASE_001,safe answer\n", encoding="utf-8")
    predictions, report = import_external_baseline(
        path,
        system_name="baseline",
        known_case_ids={"CASE_001", "CASE_002"},
        case_id_field="id",
        output_field="answer",
        retrieval_context_field=None,
    )
    assert predictions[0]["actual_output"] == "safe answer"
    assert "structured_prediction" not in predictions[0]
    assert report.missing_case_ids == ("CASE_002",)


def test_baseline_import_rejects_duplicate_and_unknown(tmp_path) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text(
        json.dumps([{"case_id": "CASE_001", "actual_output": "a"}] * 2),
        encoding="utf-8",
    )
    with pytest.raises(ContractError, match="duplicate"):
        import_external_baseline(duplicate, system_name="x", known_case_ids={"CASE_001"})
    unknown = tmp_path / "unknown.json"
    unknown.write_text('[{"case_id":"OTHER","actual_output":"a"}]', encoding="utf-8")
    with pytest.raises(ContractError, match="unknown case IDs"):
        import_external_baseline(unknown, system_name="x", known_case_ids={"CASE_001"})
