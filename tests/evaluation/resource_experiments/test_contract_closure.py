"""Final formal-experiment contract closure tests."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from fire_agent_demo.evaluation.freeze.experiment_manifest_validator import (
    validate_experiment_manifest,
)
from fire_agent_demo.evaluation.freeze.freeze_status_consistency_validator import (
    validate_freeze_status_consistency,
)
from fire_agent_demo.evaluation.freeze.publish_validator import (
    PublishMapping,
    transactional_publish_batch,
)
from fire_agent_demo.evaluation.freeze.required_validators import (
    RESOURCE_EXPERIMENT_VALIDATOR_KEYS,
    resource_validators_ok,
)
from fire_agent_demo.evaluation.resource_experiments.config import (
    ExperimentConfigError,
    load_experiment_config,
    parse_required_layers,
    resolved_required_layers_dict,
)
from fire_agent_demo.evaluation.resource_experiments.effective_contract import (
    PreExecutionContractBlockedError,
    audit_dynamic_state_coverage,
    validate_pre_execution_effective_contract,
)
from fire_agent_demo.paths import PROJECT_ROOT
from fire_agent_demo.resources.fingerprint import fingerprint_records
from fire_agent_demo.resources.manifest import build_effective_resource_manifest_from_bundle


def test_required_layers_schema_loader(tmp_path: Path):
    cfg = tmp_path / "exp.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "schema_version": "fireagent-resource-experiment-v1",
                "experiment_id": "t",
                "experiment_type": "resource_benchmark",
                "cases": {
                    "path": "benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl",
                    "split": "seed_curated",
                    "evaluate": False,
                },
                "resource_config": "configs/resources/default_v1.yaml",
                "runtime_config": "configs/runtime/default_v1.yaml",
                "execution": {
                    "method": "full_system",
                    "input_llm_mode": "off",
                    "agent_llm_mode": "off",
                    "workers": 1,
                    "shard_count": 1,
                    "shard_index": 0,
                    "resume": True,
                    "checkpoint_every": 100,
                    "warmup_cases": 0,
                    "repetitions": 1,
                    "preserve_input_order": True,
                    "fail_fast": False,
                    "max_failures": 20,
                },
                "output": {"root": "outputs/resource_experiments"},
                "required_layers": {
                    "rule_layer": False,
                    "evidence_layer": True,
                    "kg_triples": True,
                    "dynamic_state": False,
                },
            }
        ),
        encoding="utf-8",
    )
    loaded = load_experiment_config(cfg)
    assert loaded.required_layers.rule_layer is False
    assert loaded.required_layers.kg_triples is True


def test_unknown_required_layer_rejected(tmp_path: Path):
    cfg = tmp_path / "exp.yaml"
    cfg.write_text(
        yaml.safe_dump(
            {
                "schema_version": "fireagent-resource-experiment-v1",
                "experiment_id": "t",
                "experiment_type": "resource_benchmark",
                "cases": {
                    "path": "benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl",
                    "split": "seed_curated",
                    "evaluate": False,
                },
                "resource_config": "configs/resources/default_v1.yaml",
                "runtime_config": "configs/runtime/default_v1.yaml",
                "execution": {
                    "method": "full_system",
                    "input_llm_mode": "off",
                    "agent_llm_mode": "off",
                    "workers": 1,
                    "shard_count": 1,
                    "shard_index": 0,
                    "resume": True,
                    "checkpoint_every": 100,
                    "warmup_cases": 0,
                    "repetitions": 1,
                    "preserve_input_order": True,
                    "fail_fast": False,
                    "max_failures": 20,
                },
                "output": {"root": "outputs/resource_experiments"},
                "required_layers": {"unknown_layer": True},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ExperimentConfigError):
        load_experiment_config(cfg)


def test_resolved_required_layers_dict():
    class _Exp:
        required_layers = parse_required_layers({"rule_layer": False})

    class _Cfg:
        class rule_layer:
            enabled = True

        class knowledge_layer:
            enabled = True
            require_triples = False

        class dynamic_layer:
            enabled = False

    resolved = resolved_required_layers_dict(experiment=_Exp(), resource_config=_Cfg())
    assert resolved["rule_layer"] is False
    assert resolved["dynamic_state"] is False


def test_dynamic_coverage_missing_case_fails():
    class _Bundle:
        config = type(
            "C",
            (),
            {
                "dynamic_layer": type("D", (), {"default_backend": "none", "allow_default_mock": False})(),
                "safety": type("S", (), {"real_world_execution_allowed": False})(),
            },
        )()

    coverage = audit_dynamic_state_coverage(
        cases=[{"case_id": "CASE_001"}, {"case_id": "CASE_002"}],
        resource_bundle=_Bundle(),
        formal_mode=True,
        suppress_dynamic=False,
    )
    assert coverage.coverage_passed is False
    assert "CASE_001" in coverage.missing_dynamic_state_case_ids


def test_pre_execution_blocks_missing_rules():
    class _Exp:
        required_layers = parse_required_layers({"rule_layer": True})

    class _Cfg:
        class rule_layer:
            enabled = True

        class knowledge_layer:
            enabled = True
            require_triples = False

        class dynamic_layer:
            enabled = False

        class safety:
            allow_runtime_asset_mutation = False

    result = validate_pre_execution_effective_contract(
        experiment=_Exp(),
        resource_config=_Cfg(),
        resource_bundle=object(),
        effective_manifest={
            "resource_formal_eligible": True,
            "effective_rule_count": 0,
            "effective_evidence_chunk_count": 1,
            "effective_triple_count": 0,
            "real_world_execution_allowed": False,
        },
        formal_cases=[{"case_id": "C1"}],
        formal_gate_passed=True,
        formal_mode=True,
        git_clean=True,
        behind_main=0,
        suppress_dynamic=True,
    )
    assert result.passed is False
    assert "missing_required_rule_layer" in result.reasons


def test_formal_eligibility_evidence_validator():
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
    assert report["experiment_manifest_validation_passed"] is True


def test_effective_contract_required_in_freeze_keys():
    assert "effective_experiment_contract_passed" in RESOURCE_EXPERIMENT_VALIDATOR_KEYS


def test_resource_validators_require_effective_contract_when_required():
    flags = {
        "resource_manifest_validation_passed": True,
        "runtime_config_validation_passed": True,
        "experiment_manifest_validation_passed": True,
        "performance_integrity_passed": True,
        "effective_experiment_contract_passed": None,
    }
    assert resource_validators_ok(flags, resource_experiment_required=True) is False
    flags["effective_experiment_contract_passed"] = True
    assert resource_validators_ok(flags, resource_experiment_required=True) is True


def test_fingerprint_records_order_independent():
    records_a = [{"id": "b", "text": "two"}, {"id": "a", "text": "one"}]
    records_b = [{"id": "a", "text": "one"}, {"id": "b", "text": "two"}]
    sha_a = fingerprint_records(records_a, id_getter=lambda r, i: str(r["id"]))
    sha_b = fingerprint_records(records_b, id_getter=lambda r, i: str(r["id"]))
    assert sha_a == sha_b


def test_destination_inside_source_without_existing_dest(tmp_path: Path):
    src = tmp_path / "staging"
    src.mkdir()
    (src / "file.txt").write_text("x", encoding="utf-8")
    dest = src / "nested" / "out"
    report = transactional_publish_batch(
        [PublishMapping(source=src, destination=dest, required=True)],
        use_lock=False,
    )
    assert report["publish_status"] == "failed_preflight"
    assert any("inside_source" in err for err in report["errors"])


def test_lock_release_failure_status(tmp_path: Path):
    src = tmp_path / "staging" / "bundle"
    src.mkdir(parents=True)
    (src / ".keep").write_text("v1", encoding="utf-8")
    dest = tmp_path / "formal" / "bundle"
    dest.mkdir(parents=True)
    (dest / "old.txt").write_text("old", encoding="utf-8")
    with patch(
        "fire_agent_demo.evaluation.freeze.publish_validator.release_publish_lock",
        return_value=type(
            "R",
            (),
            {"released": False, "release_error": "lock stuck"},
        )(),
    ):
        report = transactional_publish_batch(
            [PublishMapping(source=src, destination=dest, required=True)],
            use_lock=True,
            repo_root=tmp_path,
        )
    assert report["publish_status"] == "passed_with_lock_warning"
    assert report["publish_completed"] is True
    assert report["lock_warning"] is True


def test_freeze_status_consistency_lock_warning():
    report = validate_freeze_status_consistency(
        paper_manifest={
            "publish_transaction_id": "tx1",
            "transaction_id": "tx1",
            "artifact_validation_status": "passed",
        },
        publish_status={
            "transaction_id": "tx1",
            "publish_status": "passed_with_lock_warning",
            "publish_completed": True,
            "formal_artifacts_modified": True,
            "rollback_attempted": False,
            "rollback_completed": False,
            "post_publish_validation_passed": False,
            "lock_warning": True,
            "lock_released": False,
            "cleanup_warning": False,
        },
        freeze_run_status={
            "transaction_id": "tx1",
            "freeze_status": "failed_lock_cleanup",
            "freeze_completion_status": "failed_lock_cleanup",
            "publish_status": "passed_with_lock_warning",
            "publish_completed": True,
            "formal_artifacts_modified": True,
            "rollback_attempted": False,
            "rollback_completed": False,
            "post_publish_validation_passed": False,
            "lock_released": False,
            "lock_warning": True,
            "cleanup_warning": False,
            "exit_code": 4,
        },
        paper_manifest_present=True,
    )
    assert report["freeze_status_consistency_passed"] is True


def test_no_4a_ablation_config_loads():
    path = PROJECT_ROOT / "configs/experiments/resource_ablation_formal_v1.example.yaml"
    loaded = load_experiment_config(path)
    assert loaded.required_layers.rule_layer is False
    assert loaded.experiment_type == "resource_ablation"
