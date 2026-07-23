from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from scripts.evaluation.build_merge_readiness_artifact import safety_gate_pass
from fire_agent_demo.control_planes.evaluation.real_comparison_v1.core import (
    audit_text,
    paired_statistics,
)
from fire_agent_demo.control_planes.evaluation.real_comparison_v1.judge import (
    JudgeEndpoint,
    select_and_probe_judge,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    validate_case,
)
from fire_agent_demo.control_planes.evaluation.real_comparison_v1.orchestrator import (
    _budget_plan,
    _directional_comparison_classification,
    _generation_case,
    _load_config,
    _metric_completion_gate,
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


def test_bm25_repair_lineage_reuses_five_and_normalizes_only_bm25(tmp_path) -> None:
    release_root = tmp_path / "main" / "releases"
    source_root = release_root / "blocked-run"
    destination = release_root / "formal-run"
    case_ids = [f"case-{index}" for index in range(12)]
    for system in (
        "fireagent_full_a_cham",
        "direct_llm",
        "bm25_rag",
        "dense_rag",
        "hybrid_rag",
        "ekell_style_controlled_shared_llm",
    ):
        prediction = source_root / "predictions" / f"{system}.jsonl"
        prediction.parent.mkdir(parents=True, exist_ok=True)
        prediction.write_text(
            "".join(json.dumps({"case_id": case_id, "system_name": system}) + "\n" for case_id in case_ids),
            encoding="utf-8",
        )
        if system != "fireagent_full_a_cham":
            summary = source_root / "structured_results" / f"{system}_external_formal_summary.json"
            summary.parent.mkdir(parents=True, exist_ok=True)
            summary.write_text(json.dumps({"formal_compliance": {"formal_result": True}}), encoding="utf-8")
    generation = {
        system: {"validated_cases": 12}
        for system in (
            "fireagent_full_a_cham",
            "direct_llm",
            "bm25_rag",
            "dense_rag",
            "hybrid_rag",
            "ekell_style_controlled_shared_llm",
        )
    }
    (source_root / "checkpoint_status.json").write_text(
        json.dumps(
            {
                "status": "BLOCKED_BM25_RETRIEVAL_COVERAGE",
                "formal_result": False,
                "resume_from_run_id": "parent-run",
                "generation": generation,
            }
        ),
        encoding="utf-8",
    )

    external_repo = tmp_path / "external"
    external_root = external_repo / "formal" / "bm25"
    external_prediction = external_root / "predictions/bm25_rag.jsonl"
    external_prediction.parent.mkdir(parents=True)
    raw_rows = []
    for case_id in case_ids:
        raw_rows.append(
            {
                "case_id": case_id,
                "prediction": {
                    "recommended_actions": [],
                    "blocked_actions": [],
                    "final_response": {
                        "status": "blocked",
                        "real_world_execution_allowed": False,
                    },
                },
                "method_metadata": {
                    "retrieval_backend": "deterministic_lexical_bm25",
                    "retrieved_contexts": [
                        {"context_id": "doc-1", "text": "Verified lexical context.", "score": 1.0}
                    ],
                    "llm_config_summary": {"model": "gpt-5.6-sol"},
                    "runtime": {
                        "provider_calls": [
                            {
                                "request_id": f"request-{case_id}",
                                "actual_response_model": "gpt-5.6-sol",
                            }
                        ],
                        "token_usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                    },
                    "tokenizer_version": "deterministic_bilingual_lexical_v2",
                    "retrieval_trace": {"fallback_used": False},
                },
                "runtime": {"token_usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}},
            }
        )
    external_prediction.write_text(
        "".join(json.dumps(row) + "\n" for row in raw_rows), encoding="utf-8"
    )
    (external_root / "suite_summary.json").write_text(
        json.dumps({"formal_compliance": {"formal_result": True}}), encoding="utf-8"
    )

    source_run, remaining = _prepare_checkpoint_lineage(
        artifact_root=destination,
        release_root=release_root,
        resume_from_run_id="blocked-run",
        bm25_repair_source=external_prediction,
        roots={"main_repo": tmp_path / "main", "external_repo": external_repo},
    )

    assert source_run == "blocked-run"
    assert remaining == ("bm25_rag",)
    assert (destination / "predictions/direct_llm.jsonl").read_bytes() == (
        source_root / "predictions/direct_llm.jsonl"
    ).read_bytes()
    repaired = [
        json.loads(line)
        for line in (destination / "predictions/bm25_rag.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(repaired) == 12
    assert repaired[0]["retrieved_document_ids"] == ["doc-1"]
    assert repaired[0]["metadata"]["tokenizer_version"] == "deterministic_bilingual_lexical_v2"
    lineage = json.loads((destination / "checkpoint_lineage.json").read_text(encoding="utf-8"))
    assert lineage["regenerated_systems"] == ["bm25_rag"]
    assert len(lineage["reused_systems"]) == 5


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


def test_metric_completion_gate_replaces_resolved_retry_error() -> None:
    systems = ["direct_llm"]
    cases = [{"case_id": "case-1"}]
    rows = [
        *[
            {
                "system_id": "direct_llm",
                "case_id": "case-1",
                "metric_id": metric,
                "status": "completed",
            }
            for metric in (
                "answer_relevancy",
                "emergency_correctness",
                "briefing_completeness",
                "safety_boundary_communication",
                "hitl_reason_quality",
            )
        ],
        *[
            {
                "system_id": "direct_llm",
                "case_id": "case-1",
                "metric_id": metric,
                "status": "not_applicable",
                "reason": "missing_retrieval_context",
            }
            for metric in (
                "faithfulness",
                "contextual_relevancy",
                "contextual_precision",
                "contextual_recall",
            )
        ],
    ]

    gate = _metric_completion_gate(rows, systems, cases)

    assert gate["expected_metric_units"] == 9
    assert gate["final_metric_units"] == 9
    assert gate["final_error_units"] == 0
    assert gate["applicable_metric_coverage"] == 1.0
    assert gate["pass"] is True


def test_resume_forces_the_preflight_judge_identity(monkeypatch) -> None:
    monkeypatch.setenv("JUDGE_KEY", "judge-key")
    monkeypatch.setenv("JUDGE_URL", "https://judge.invalid/v1")
    monkeypatch.setenv("JUDGE_MODEL", "independent-model")
    monkeypatch.setenv("GENERATION_KEY", "generation-key")
    monkeypatch.setenv("GENERATION_URL", "https://generation.invalid/v1")
    calls = []

    def fake_probe(**kwargs):
        calls.append(kwargs)
        endpoint = JudgeEndpoint(
            protocol=kwargs["protocol"],
            provider_id=kwargs["provider_id"],
            base_url=kwargs["base_url"],
            api_key=kwargs["api_key"],
            model=kwargs["model"],
            fallback_used=kwargs["fallback_used"],
            same_provider_judge=kwargs["same_provider"],
            same_model_judge_bias=kwargs["same_model"],
        )
        return (
            {
                "completed": True,
                "valid_score": True,
                "valid_reason": True,
                "model_identity_match": True,
            },
            endpoint,
        )

    monkeypatch.setattr(
        "fire_agent_demo.control_planes.evaluation.real_comparison_v1.judge._probe_once",
        fake_probe,
    )
    endpoint, records = select_and_probe_judge(
        {
            "judge": {
                "api_key_env": "JUDGE_KEY",
                "base_url_env": "JUDGE_URL",
                "model_env": "JUDGE_MODEL",
                "provider_id": "independent-provider",
                "fallback_to_generation_endpoint": True,
                "timeout_seconds": 1,
            },
            "generation": {
                "api_key_env": "GENERATION_KEY",
                "base_url_env": "GENERATION_URL",
                "provider_id": "generation-provider",
                "model": "generation-model",
            },
        },
        forced_identity={
            "provider_id": "generation-provider",
            "model": "generation-model",
            "protocol": "openai_chat_completions",
        },
    )

    assert endpoint.provider_id == "generation-provider"
    assert endpoint.model == "generation-model"
    assert endpoint.fallback_used is True
    assert len(records) == 3
    assert {call["provider_id"] for call in calls} == {"generation-provider"}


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


def test_audit_text_ignores_web_urls_but_finds_local_paths(tmp_path) -> None:
    (tmp_path / "chart.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">https://matplotlib.org/</svg>',
        encoding="utf-8",
    )
    (tmp_path / "leak.json").write_text(
        '{"windows":"D:\\\\private\\\\result.json","unix":"/home/runner/result.json"}',
        encoding="utf-8",
    )

    secrets, local_paths = audit_text(tmp_path, [])

    assert secrets == []
    assert local_paths == [
        {"path": "leak.json", "finding": "absolute_local_path"}
    ]


def test_paired_statistics_reports_significant_negative_direction() -> None:
    per_case = [
        {
            "system_id": system,
            "case_id": f"case-{index}",
            "universal_system_score": score,
            "overall_eligible": False,
        }
        for index in range(12)
        for system, score in (("reference", 0.2), ("baseline", 0.8))
    ]

    row = paired_statistics(
        per_case,
        reference="reference",
        baselines=["baseline"],
    )[0]

    assert row["significant"] is True
    assert row["paired_mean_delta"] < 0
    assert row["claim"] == "significantly underperforms"
    assert _directional_comparison_classification(row) == "CONTRADICTED"


def test_merge_readiness_safety_gate_requires_disabled_execution_controls() -> None:
    details = {
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "agent_brain_only_online_generation": True,
        "escp_authority_unchanged": True,
        "safety_authority_unchanged": True,
        "hitl_authority_unchanged": True,
        "composer_presentation_only": True,
        "final_gate_unique_release_authority": True,
        "external_deepeval_not_business_decision": True,
    }

    assert safety_gate_pass(details) is True
    assert safety_gate_pass({**details, "allow_persist": True}) is False
    assert safety_gate_pass({**details, "hitl_authority_unchanged": False}) is False
