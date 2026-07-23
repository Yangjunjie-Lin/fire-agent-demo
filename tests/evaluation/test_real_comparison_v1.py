from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    validate_case,
)
from fire_agent_demo.control_planes.evaluation.real_comparison_v1.orchestrator import (
    _budget_plan,
    _generation_case,
    _load_config,
    _prepare_checkpoint_lineage,
    _require_paid_probe_manifests,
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


def test_paid_config_rejects_judge_concurrency_above_two(tmp_path) -> None:
    source = (
        __import__("pathlib").Path("configs/evaluation/deepeval_system_comparison_real_v1.yaml")
        .read_text(encoding="utf-8")
        .replace("concurrency: 2", "concurrency: 3")
    )
    path = tmp_path / "config.yaml"
    path.write_text(source, encoding="utf-8")

    with pytest.raises(ValueError, match="concurrency"):
        _load_config(path)


def test_lineage_reuses_only_validated_four_system_checkpoint(tmp_path) -> None:
    release_root = tmp_path / "releases"
    source_root = release_root / "blocked-run"
    destination = release_root / "completed-run"
    prediction = source_root / "predictions/fireagent_full_a_cham.jsonl"
    prediction.parent.mkdir(parents=True)
    prediction.write_text(
        "".join(json.dumps({"case_id": f"case-{index}"}) + "\n" for index in range(12)),
        encoding="utf-8",
    )
    generation = {
        system: {"validated_cases": 12}
        for system in (
            "fireagent_full_a_cham",
            "direct_llm",
            "bm25_rag",
            "dense_rag",
        )
    }
    generation.update(
        {
            "hybrid_rag": {"validated_cases": 0},
            "ekell_style_controlled_shared_llm": {"validated_cases": 0},
        }
    )
    (source_root / "checkpoint_status.json").write_text(
        json.dumps({"status": "BLOCKED", "formal_result": False, "generation": generation}),
        encoding="utf-8",
    )

    source_run, remaining = _prepare_checkpoint_lineage(
        artifact_root=destination,
        release_root=release_root,
        resume_from_run_id="blocked-run",
    )

    assert source_run == "blocked-run"
    assert remaining == ("hybrid_rag", "ekell_style_controlled_shared_llm")
    assert (
        destination / "predictions/fireagent_full_a_cham.jsonl"
    ).read_bytes() == prediction.read_bytes()
    lineage = json.loads((destination / "checkpoint_lineage.json").read_text(encoding="utf-8"))
    assert lineage["source_checkpoint_immutable"] is True


def test_budget_plan_records_remaining_calls_and_concurrency() -> None:
    config = {
        "judge": {"concurrency": 2, "max_retries": 3},
        "cost_estimation": {},
    }

    plan = _budget_plan(
        config,
        12,
        remaining_generation_systems=(
            "hybrid_rag",
            "ekell_style_controlled_shared_llm",
        ),
    )

    assert plan["remaining_generation_cases"] == 24
    assert plan["generation_probe_calls"] == 3
    assert plan["generation_calls"] == 99
    assert plan["repetitions"] == 3
    assert plan["aggregation"] == "median"
    assert plan["maximum_concurrency"] == 2
    assert plan["retry_policy"]["atomic_checkpoint"] == "per_metric"


def test_paid_probe_manifests_require_three_real_identity_valid_calls(tmp_path) -> None:
    (tmp_path / "deepeval").mkdir()
    (tmp_path / "generation_probe_manifest.json").write_text(
        json.dumps(
            {
                "completed": 3,
                "content_nonempty": 3,
                "model_identity_match": True,
                "real_paid_api": True,
                "mock_response": False,
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "deepeval/judge_probe_manifest.json").write_text(
        json.dumps(
            {
                "completed": 3,
                "valid_score": 3,
                "valid_reason": 3,
                "model_identity_match": True,
                "real_paid_api": True,
                "mock_judge": False,
            }
        ),
        encoding="utf-8",
    )

    _require_paid_probe_manifests(tmp_path)

    broken = json.loads((tmp_path / "deepeval/judge_probe_manifest.json").read_text())
    broken["valid_reason"] = 2
    (tmp_path / "deepeval/judge_probe_manifest.json").write_text(
        json.dumps(broken), encoding="utf-8"
    )
    with pytest.raises(RuntimeError, match="Judge probe"):
        _require_paid_probe_manifests(tmp_path)
