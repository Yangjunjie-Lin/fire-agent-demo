"""Final contract and freeze gate closure tests."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from fire_agent_demo.evaluation.freeze.experiment_manifest_validator import (
    validate_experiment_manifest,
)
from fire_agent_demo.evaluation.freeze.freeze_status_consistency_validator import (
    validate_freeze_status_consistency,
)
from fire_agent_demo.evaluation.freeze.performance_integrity_validator import (
    validate_performance_integrity,
)
from fire_agent_demo.evaluation.resource_experiments.effective_contract import (
    audit_dynamic_state_coverage,
    build_formal_ineligibility_reasons,
    compute_final_formal_eligible,
    validate_post_execution_integrity,
)
from fire_agent_demo.resources.manifest import build_resource_manifest
from fire_agent_demo.scenario_runner.inputs import (
    resolve_bundle_default_dynamic_state,
)


def _valid_performance(**overrides) -> dict:
    base = {
        "case_count": 2,
        "success_count": 2,
        "failure_count": 0,
        "failure_rate": 0.0,
        "formal_execution_count": 2,
        "formal_wall_clock_seconds": 2.0,
        "total_wall_clock_seconds": 2.0,
        "latency_ms": {"p50": 10.0, "p95": 20.0, "p99": 30.0, "mean": 12.0, "max": 35.0},
        "throughput": {
            "formal_cases_per_second": 1.0,
            "successful_formal_cases_per_second": 1.0,
            "total_run_cases_per_second": 1.0,
        },
        "module_latency_ms": {"router": {"mean": 1.0, "max": 2.0}},
    }
    base.update(overrides)
    return base


def test_performance_integrity_false_blocks_post_integrity():
    perf = _valid_performance(latency_ms={"p50": 30.0, "p95": 10.0, "p99": 5.0, "mean": 12.0, "max": 35.0})
    validation = validate_performance_integrity(perf)
    assert validation["performance_integrity_passed"] is False
    post = validate_post_execution_integrity(
        formal_case_failures=0,
        resource_mutation_detected=False,
        performance_integrity_passed=False,
    )
    assert post.passed is False
    assert "performance_integrity_failed" in post.reasons


def test_all_zero_latencies_fail_performance_integrity():
    perf = _valid_performance(
        latency_ms={"p50": 0.0, "p95": 0.0, "p99": 0.0, "mean": 0.0, "max": 0.0},
    )
    validation = validate_performance_integrity(perf)
    assert validation["performance_integrity_passed"] is False


def test_throughput_inconsistency_fails():
    perf = _valid_performance(
        throughput={"formal_cases_per_second": 99.0, "successful_formal_cases_per_second": 1.0},
    )
    validation = validate_performance_integrity(perf)
    assert validation["performance_integrity_passed"] is False


def test_valid_performance_passes():
    validation = validate_performance_integrity(_valid_performance())
    assert validation["performance_integrity_passed"] is True


def test_final_formal_eligible_single_formula():
    eligible = compute_final_formal_eligible(
        formal_mode=True,
        formal_gate_passed=True,
        pre_contract_passed=True,
        post_integrity_passed=True,
        effective_manifest_validation_passed=True,
        performance_integrity_passed=True,
        effective_experiment_contract_passed=True,
        resource_mutation_detected=False,
        formal_case_failure_count=0,
    )
    ineligible = compute_final_formal_eligible(
        formal_mode=True,
        formal_gate_passed=True,
        pre_contract_passed=True,
        post_integrity_passed=False,
        effective_manifest_validation_passed=True,
        performance_integrity_passed=True,
        effective_experiment_contract_passed=True,
        resource_mutation_detected=False,
        formal_case_failure_count=0,
    )
    assert eligible is True
    assert ineligible is False


def test_manifest_validator_rejects_eligibility_mismatch():
    manifest = {
        "schema_version": "fireagent-experiment-manifest-v1",
        "experiment_id": "e",
        "run_id": "r",
        "dataset_sha256": "d",
        "resource_bundle_sha256": "b",
        "runtime_config_sha256": "c",
        "method": "full_system",
        "formal_mode": True,
        "formal_eligible": True,
        "experiment_formal_eligible": False,
        "formal_eligible_set_by": "formal_gate_effective_contract_and_post_run_integrity",
        "effective_experiment_contract_passed": True,
        "pre_execution_effective_contract_passed": True,
        "post_execution_integrity_passed": True,
        "performance_integrity_passed": True,
        "formal_eligibility_evidence": {
            "formal_mode": True,
            "parent_formal_gate_passed": True,
            "pre_execution_effective_contract_passed": True,
            "post_execution_integrity_passed": True,
            "effective_experiment_contract_passed": True,
            "effective_manifest_validation_passed": True,
            "performance_integrity_passed": True,
            "resource_mutation_detected": False,
            "formal_case_failure_count": 0,
            "git_clean_at_start": True,
            "behind_main": 0,
        },
    }
    report = validate_experiment_manifest(manifest)
    assert report["experiment_manifest_validation_passed"] is False


def test_backend_name_without_provider_not_available():
    bundle = SimpleNamespace(
        config=SimpleNamespace(
            dynamic_layer=SimpleNamespace(
                default_backend="case_snapshot",
                allow_default_mock=False,
            ),
            safety=SimpleNamespace(real_world_execution_allowed=False),
        )
    )
    default = resolve_bundle_default_dynamic_state(bundle, formal_mode=True, case_id="C1")
    assert default.available is False
    assert "bundle_default_not_implemented" in default.reasons


def test_invalid_case_snapshot_recorded_without_stopping_audit():
    valid = {
        "schema_version": "fireagent-dynamic-state-v1",
        "source": "case_snapshot",
        "timestamp": "2020-01-15T12:00:00Z",
        "is_realtime": False,
        "routes": {},
        "sensors": {},
        "equipment": {},
        "resources": {},
        "occupancy": {},
    }
    cases = [
        {"case_id": "GOOD", "dynamic_state": valid},
        {"case_id": "BAD", "dynamic_state": {"not_valid": True}},
    ]
    bundle = SimpleNamespace(
        config=SimpleNamespace(
            dynamic_layer=SimpleNamespace(
                default_backend="none",
                allow_default_mock=False,
            ),
            safety=SimpleNamespace(real_world_execution_allowed=False),
        )
    )
    coverage = audit_dynamic_state_coverage(
        cases=cases,
        resource_bundle=bundle,
        formal_mode=True,
        suppress_dynamic=False,
    )
    assert "BAD" in coverage.invalid_dynamic_state_case_ids
    assert "GOOD" not in coverage.invalid_dynamic_state_case_ids
    assert coverage.valid_dynamic_state_case_count == 1
    assert coverage.coverage_passed is False


def test_freeze_consistency_passed_flow():
    report = validate_freeze_status_consistency(
        paper_manifest={
            "publish_transaction_id": "tx1",
            "transaction_id": "tx1",
            "artifact_validation_status": "passed",
            "publish_status": "not_started",
            "freeze_status": "pending",
            "freeze_completion_status": "pending",
        },
        freeze_run_status={
            "transaction_id": "tx1",
            "freeze_status": "passed",
            "freeze_completion_status": "passed",
            "publish_status": "passed",
            "publish_completed": True,
            "formal_artifacts_modified": True,
            "rollback_attempted": False,
            "rollback_completed": False,
            "post_publish_validation_passed": True,
            "lock_released": True,
            "cleanup_warning": False,
            "lock_warning": False,
            "exit_code": 0,
        },
        publish_status={
            "transaction_id": "tx1",
            "publish_status": "passed",
            "publish_completed": True,
            "formal_artifacts_modified": True,
            "rollback_attempted": False,
            "rollback_completed": False,
            "post_publish_validation_passed": True,
            "lock_released": True,
            "cleanup_warning": False,
            "lock_warning": False,
        },
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_freeze_consistency_tx_mismatch_fails():
    report = validate_freeze_status_consistency(
        publish_status={"transaction_id": "tx1", "publish_status": "passed", "publish_completed": True, "formal_artifacts_modified": True},
        freeze_run_status={"transaction_id": "tx2", "freeze_status": "passed", "publish_status": "passed", "lock_released": True},
    )
    assert report["freeze_status_consistency_passed"] is False


def test_formal_evidence_requires_formal_mode_true():
    manifest = {
        "schema_version": "fireagent-experiment-manifest-v1",
        "experiment_id": "e",
        "run_id": "r",
        "dataset_sha256": "d",
        "resource_bundle_sha256": "b",
        "runtime_config_sha256": "c",
        "method": "full_system",
        "formal_mode": True,
        "formal_eligible": True,
        "experiment_formal_eligible": True,
        "formal_eligible_set_by": "formal_gate_effective_contract_and_post_run_integrity",
        "effective_experiment_contract_passed": True,
        "pre_execution_effective_contract_passed": True,
        "post_execution_integrity_passed": True,
        "performance_integrity_passed": True,
        "formal_eligibility_evidence": {
            "formal_mode": False,
            "parent_formal_gate_passed": True,
            "pre_execution_effective_contract_passed": True,
            "post_execution_integrity_passed": True,
            "effective_experiment_contract_passed": True,
            "effective_manifest_validation_passed": True,
            "performance_integrity_passed": True,
            "resource_mutation_detected": False,
            "formal_case_failure_count": 0,
            "git_clean_at_start": True,
            "behind_main": 0,
        },
    }
    report = validate_experiment_manifest(manifest)
    assert report["experiment_manifest_validation_passed"] is False


def test_coverage_count_consistency():
    valid = {
        "schema_version": "fireagent-dynamic-state-v1",
        "source": "case_snapshot",
        "timestamp": "2020-01-15T12:00:00Z",
        "is_realtime": False,
        "routes": {},
        "sensors": {},
        "equipment": {},
        "resources": {},
        "occupancy": {},
    }
    cases = [
        {"case_id": "A", "dynamic_state": valid},
        {"case_id": "B"},
        {"case_id": "C", "dynamic_state": {"bad": True}},
    ]
    bundle = SimpleNamespace(
        config=SimpleNamespace(
            dynamic_layer=SimpleNamespace(default_backend="none", allow_default_mock=False),
            safety=SimpleNamespace(real_world_execution_allowed=False),
        )
    )
    coverage = audit_dynamic_state_coverage(
        cases=cases,
        resource_bundle=bundle,
        formal_mode=True,
        suppress_dynamic=False,
    )
    assert (
        coverage.valid_dynamic_state_case_count
        + len(coverage.missing_dynamic_state_case_ids)
        + len(coverage.invalid_dynamic_state_case_ids)
        == coverage.formal_case_count
    )
    assert "C" in coverage.invalid_dynamic_state_errors


def test_ineligibility_reasons_include_performance_failure():
    reasons = build_formal_ineligibility_reasons(
        formal_mode=True,
        formal_gate_passed=True,
        pre_contract_passed=True,
        pre_contract_reasons=[],
        post_integrity_passed=False,
        post_integrity_reasons=["performance_integrity_failed"],
        performance_integrity_passed=False,
        effective_manifest_validation_passed=True,
        effective_experiment_contract_passed=False,
        resource_mutation_detected=False,
        formal_case_failure_count=0,
        git_clean=True,
        behind_main=0,
    )
    assert "performance_integrity_failed" in reasons
    assert "post_execution_integrity_failed" in reasons


def test_failure_count_inconsistency_fails_performance_integrity():
    perf = _valid_performance(case_count=5, success_count=2, failure_count=0)
    validation = validate_performance_integrity(perf)
    assert validation["performance_integrity_passed"] is False


def test_parent_evidence_and_triple_sha_independent(tmp_path):
    from fire_agent_demo.resources import load_resource_bundle
    from tests.resources.test_resource_bundle import _minimal_bundle_yaml, _write_jsonl
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        config_path = _minimal_bundle_yaml(tmp)
        _write_jsonl(
            tmp / "knowledge" / "evidence_chunks.jsonl",
            [{"chunk_id": "CHK_1", "text": "evidence"}],
        )
        _write_jsonl(
            tmp / "knowledge" / "triples.jsonl",
            [{"triple_id": "T1", "subject": "a", "predicate": "b", "object": "c"}],
        )
        bundle = load_resource_bundle(config_path, repo_root=tmp)
        manifest = build_resource_manifest(bundle)
        knowledge = manifest["knowledge_layer"]
        assert knowledge["evidence_corpus_sha256"]
        assert knowledge["triple_corpus_sha256"]
        assert knowledge["evidence_corpus_sha256"] != knowledge["triple_corpus_sha256"]
