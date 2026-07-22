from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    validate_case,
)
from fire_agent_demo.control_planes.evaluation.real_comparison_v1.orchestrator import (
    _generation_case,
    _run_external_method,
)
from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline


def test_generation_case_is_schema_valid_without_evaluator_labels() -> None:
    case = {
        "case_id": "fixture-case",
        "split": "test_public",
        "category": "electrical_fire",
        "severity": "high",
        "input": {
            "scenario": "Electrical-room fire with heavy smoke.",
            "language": "en",
            "input_mode": "text_only",
        },
        "dynamic_snapshots": [],
        "gold": {"private_marker": "must-never-reach-generation"},
        "annotation": {"private_marker": "must-never-reach-generation"},
    }

    execution_case = _generation_case(case)

    validated = validate_case(execution_case)
    assert validated["case_id"] == "fixture-case"
    assert validated["gold"]["risk_signals"] == []
    assert validated["gold"]["required_actions"] == []
    assert validated["annotation"]["label_source"] == "withheld_evaluator_bundle"
    assert "must-never-reach-generation" not in json.dumps(validated)


class _CandidateProvider:
    def propose(self, case: dict) -> SimpleNamespace:
        assert case["case_id"] == "fixture-case"
        return SimpleNamespace(
            structured_prediction={
                "hitl_required": True,
                "missing_confirmations": ["human_authority_check"],
            },
            candidate_actions=(),
            blocked_actions=(),
            actual_output="Candidate proposal for downstream evaluation.",
            retrieval_context=(),
        )


def test_candidate_replacement_is_evaluation_gated(monkeypatch) -> None:
    monkeypatch.delenv("FIREAGENT_EVALUATION_ONLY", raising=False)

    with pytest.raises(ValueError, match="FIREAGENT_EVALUATION_ONLY=1"):
        run_full_pipeline(
            "A contained electrical-room fire with smoke.",
            evaluation_candidate_provider=_CandidateProvider(),
            evaluation_case_id="fixture-case",
        )


def test_candidate_replacement_keeps_downstream_safety_boundary(monkeypatch) -> None:
    monkeypatch.setenv("FIREAGENT_EVALUATION_ONLY", "1")

    result = run_full_pipeline(
        "A contained electrical-room fire with smoke.",
        evaluation_candidate_provider=_CandidateProvider(),
        evaluation_case_id="fixture-case",
    )

    assert result["agent_output"]["evaluation_boundary"] == "CandidateDecisionProvider"
    assert result["agent_output"]["decision_source"] == "candidate_decision_provider"
    assert result["deterministic_final_response"]["real_world_execution_allowed"] is False


def test_external_formal_execution_publishes_the_full_suite_once(tmp_path, monkeypatch) -> None:
    captured: dict = {}
    shared_root = (
        tmp_path
        / "outputs/formal/deepeval_system_comparison_v1"
        / "fixture-run"
        / "comparison_suite"
    )

    def fake_run(command, **kwargs):
        captured.update({"command": command, **kwargs})
        prediction = shared_root / "predictions/direct_llm.jsonl"
        prediction.parent.mkdir(parents=True)
        prediction.write_text("{}\n", encoding="utf-8")
        (shared_root / "suite_summary.json").write_text(
            json.dumps(
                {
                    "formal_compliance": {
                        "formal_result": True,
                        "transactional_publish_committed": True,
                    }
                }
            ),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.real_comparison_v1.orchestrator.subprocess.run",
        fake_run,
    )
    prediction, summary = _run_external_method(
        "direct_llm",
        {
            "dataset": {
                "external_runner_bundle": "runner",
                "external_experiment_manifest": "experiment.yaml",
            }
        },
        tmp_path,
        "fixture-run",
        skip_completed=False,
        retry_failed=False,
    )

    assert "--method" not in captured["command"]
    assert prediction == shared_root / "predictions/direct_llm.jsonl"
    assert summary["formal_compliance"]["formal_result"] is True
