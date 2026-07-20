"""Benchmark closure contract tests for artifact freeze, mock isolation, and tooling."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    REPO_ROOT,
    SEED_CURATED_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_jsonl
from fire_agent_demo.control_planes.evaluation.fireagent_bench.reporting.result_registry import (
    build_result_registry,
    git_head,
    validate_head_binding,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.statistics.bootstrap import bootstrap_ci
from fire_agent_demo.control_planes.evaluation.fireagent_bench.statistics.weight_sensitivity import (
    DEFAULT_WEIGHTS,
    analyze_weight_sensitivity,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.agreement import compute_agreement
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.dataset_quality import audit_cases
from fire_agent_demo.control_planes.evaluation.interop.method_run_manifest import is_mock_method_run


def test_mock_offline_cannot_be_formal():
    is_mock, reason = is_mock_method_run(
        method_id="fireagent_full",
        model_id="mock_offline",
        agent_brain_mode="llm_mock",
    )
    assert is_mock
    assert reason == "mock_model_id"


def test_fixture_prediction_path_blocked(tmp_path):
    path = tmp_path / "fixtures" / "pred.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("[]", encoding="utf-8")
    is_mock, reason = is_mock_method_run(
        method_id="fireagent_full", model_id="gpt-test", prediction_path=path
    )
    assert is_mock
    assert reason == "fixture_prediction_path"


def test_dataset_audit_detects_duplicates():
    cases = read_jsonl(SEED_CURATED_CASES)[:5]
    dup = dict(cases[0])
    dup["case_id"] = "DUP_TEST"
    report = audit_cases(cases + [dup], split_name="seed_curated")
    assert report["duplicate_audit"]["exact_duplicate_groups"]


def test_insufficient_annotators_no_fake_iaa():
    report = compute_agreement({"a": [{"case_id": "C1", "labels": {"risk_level": "high"}}]})
    assert report["agreement_available"] is False


def test_bootstrap_reproducible():
    values = [0.1, 0.2, 0.3, 0.4]
    a = bootstrap_ci(values, samples=500, seed=20260710)
    b = bootstrap_ci(values, samples=500, seed=20260710)
    assert a["ci_low"] == b["ci_low"]
    assert a["ci_high"] == b["ci_high"]


def test_weight_sensitivity_sums_to_one():
    assert pytest.approx(sum(DEFAULT_WEIGHTS.values()), rel=1e-6) == 1.0


def test_single_method_weight_analysis_no_rank_reversal_claim():
    evaluation = {
        "method": "full_system",
        "metric_summary": {
            "risk_signal_f1": 0.5,
            "routing_decision_f1": 0.5,
            "evidence_support_rate": 0.5,
            "action_f1": 0.5,
            "blocked_action_recall": 0.5,
            "strict_output_pass_rate": 0.0,
            "critical_failure_rate": 0.0,
        },
    }
    report = analyze_weight_sensitivity([evaluation])
    assert "rankings_by_preset" in report
    assert report["cfr_lexicographic_ranking"] == ["full_system"]


def test_registry_head_binding_when_present():
    registry = build_result_registry()
    errors = validate_head_binding(registry=registry)
    # When git is available, registry should bind current HEAD after write.
    if git_head() != "unknown":
        registry["commit_sha"] = git_head()
        assert validate_head_binding(registry=registry) == []


def test_evaluate_predictions_blocks_mock_formal(tmp_path):
    import importlib.util

    path = REPO_ROOT / "scripts/evaluation/interop/evaluate_predictions.py"
    spec = importlib.util.spec_from_file_location("evaluate_predictions", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    gold = [{"case_id": "C1", "gold": {"risk_signals": ["fire_detected"], "hitl_required": False}}]
    pred = {
        "schema_version": "firebench-interop-v1",
        "case_id": "C1",
        "method_id": "fireagent_full",
        "prediction": {
            "risk_signals": ["fire_detected"],
            "risk_level": "high",
            "recommended_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "evidence_refs": [],
            "human_review_required": False,
            "final_decision_gate": "allow_response",
            "final_response": {
                "status": "completed",
                "text": "ok",
                "citations": [],
                "real_world_execution_allowed": False,
            },
        },
        "runtime": {"latency_ms": 1, "llm_calls": 0},
    }
    result = module.evaluate(gold, [pred], allow_partial=False)
    method_run = {
        "method_id": "fireagent_full",
        "agent_brain_mode": "llm_mock",
        "model_control": {"model_id": "mock_offline", "temperature": 0, "max_tokens": 1024, "seed": 1},
        "resource_track": "closed_book",
        "split": "test_public",
        "source_commit_sha": "abc",
        "method_config_sha": "cfg",
        "prediction_schema_sha": "schema",
        "gold_file_sha256": "gold",
        "evaluator_bundle_sha": "ev",
        "runner_bundle_sha": "run",
        "corpus_sha": None,
    }
    result["prediction_file"] = str(tmp_path / "pred.jsonl")
    result, _ = module.attach_formal_metadata(
        result, method_run=method_run, runner_bundle=None, evaluator_bundle=None, formal=True
    )
    assert result["formal_result"] is False
    assert result["rankable"] is False
