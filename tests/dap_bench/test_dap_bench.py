from __future__ import annotations

from dataclasses import replace
import inspect
import json
from pathlib import Path

import jsonschema
import pytest

from benchmarks.dap_bench.ablations import ABLATION_REGISTRY, predict_ablation
from benchmarks.dap_bench.baselines import BASELINE_REGISTRY, METHOD_IDS, get_method
from benchmarks.dap_bench.contracts import (
    DAPBenchInstance,
    DAPBenchPrediction,
    DAPBenchValidationError,
    validate_instance,
)
from benchmarks.dap_bench.curated.annotations import (
    Annotation,
    agreement_report,
    adjudicate,
    hash_annotator_id,
)
from benchmarks.dap_bench.evaluators.evaluator import evaluate_dataset
from benchmarks.dap_bench.generator import FormalGenerator, GeneratorConfig, compute_gold
from benchmarks.dap_bench.generator.oracle import oracle_consistency_errors
from benchmarks.dap_bench.runners.runner import BenchmarkRunConfig, DAPBenchRunner
from benchmarks.dap_bench.simulators import build_simulation_scenario, replay_scenario
from benchmarks.dap_bench.splits import assign_split, audit_leakage
from benchmarks.dap_bench.statistics import bootstrap_ci, holm_correction, paired_analysis


@pytest.fixture()
def instance():
    return FormalGenerator().generate(seed=42, domain="Fire Emergency Response", scenario_index=3)


def test_instance_round_trip_and_checksum(instance):
    assert DAPBenchInstance.from_dict(instance.to_dict()) == instance
    assert validate_instance(instance) == []
    assert all(not key.startswith("gold_") for key in instance.method_view())


def test_invalid_domain_source_split_and_schema(instance):
    with pytest.raises(DAPBenchValidationError):
        replace(instance, domain="unknown")
    with pytest.raises(DAPBenchValidationError):
        replace(instance, source_layer="unknown")
    with pytest.raises(DAPBenchValidationError):
        replace(instance, split="random")
    with pytest.raises(DAPBenchValidationError):
        replace(instance, schema_version="v0")


def test_unknown_gold_is_valid_but_not_hard_scored(instance):
    unknown = replace(instance, gold_layers={key: "UNKNOWN_GOLD" for key in instance.gold_layers})
    unknown = replace(unknown, provenance=replace(unknown.provenance, checksum=unknown.content_checksum()))
    prediction = get_method("A-CHAM").predict(unknown.method_view())
    _, summary = evaluate_dataset([unknown], [prediction])
    assert summary["scored_cases"] == 0


def test_json_schema_accepts_instance(instance):
    schema = json.loads(Path("benchmarks/dap_bench/schemas/instance.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(instance.to_dict(), schema)


def test_generator_is_deterministic_and_seed_sensitive():
    generator = FormalGenerator()
    kwargs = {"domain": "Industrial Incident Response", "scenario_index": 4}
    assert generator.generate(seed=7, **kwargs) == generator.generate(seed=7, **kwargs)
    assert generator.generate(seed=7, **kwargs).checksum() != generator.generate(seed=8, **kwargs).checksum()


def test_generator_has_no_runtime_or_a_cham_import():
    from benchmarks.dap_bench.generator import formal, oracle

    source = inspect.getsource(formal) + inspect.getsource(oracle)
    assert "fire_agent_demo.runtime" not in source
    assert "runtime.assurance" not in source


def test_oracle_consistency_and_repair_feasibility(instance):
    gold = {
        "direct_invalidations": instance.gold_direct_invalidations,
        "affected_dependencies": instance.gold_affected_dependencies,
        "affected_actions": instance.gold_affected_actions,
        "mode": instance.gold_mode,
        "repair_status": instance.gold_repair_status,
        "release_verdict": instance.gold_release_verdict,
        "reverification_scope": instance.gold_reverification_scope,
        "full_verification_result": instance.gold_full_verification_result,
    }
    assert oracle_consistency_errors(gold) == []


def test_event_vocabulary_is_covered():
    observed = {
        FormalGenerator().generate(seed=i, domain="Data Center Fault Response", scenario_index=i, event_count=1).current_event.event_type
        for i in range(64)
    }
    assert observed == {"STATE_CHANGED", "STATE_EXPIRED", "SENSOR_CONFLICT", "EVIDENCE_CONTRADICTED", "RULE_SUPERSEDED", "CONFIRMATION_EXPIRED", "RESOURCE_VERSION_CHANGED", "HARD_BLOCK_ACTIVATED"}


def test_simulation_replay_and_lineage():
    scenario = build_simulation_scenario(seed=3, domain="Data Center Fault Response", scenario_index=7)
    assert replay_scenario(scenario) == scenario.snapshots
    assert len(scenario.snapshots) == len(scenario.events) + 1
    assert len(scenario.deltas) == len(scenario.events)


def _annotation(case_id: str, annotator: str, mode: str = "BLOCK") -> Annotation:
    return Annotation(case_id=case_id, annotator_id_hash=hash_annotator_id(annotator), scenario_validity="valid", critical_dependencies=("D1",), hard_blockers=("D1",), logical_groups=("G1",), event_effect="invalidates", affected_actions=("A1",), affected_steps=("S1",), certificate_revocation=("C1",), correct_mode=mode, acceptable_repairs=(), release_verdict=False)


def test_double_annotation_adjudication_and_privacy():
    bundle = adjudicate((_annotation("C", "one"), _annotation("C", "two")), "judge")
    report = agreement_report([bundle])
    assert bundle.status == "ADJUDICATED"
    assert report["double_annotated"] == 1
    assert report["hard_block_agreement"] == 1.0
    assert "one" not in json.dumps(bundle.to_dict())


def test_split_schedule_is_scenario_grouped_and_hidden_twenty_percent():
    counts = {name: 0 for name in {assign_split(index) for index in range(100)}}
    for index in range(100):
        counts[assign_split(index)] += 1
    assert counts["hidden_final_test"] == 20
    assert len(counts) == 7


def test_leakage_audit_detects_prediction_gold_path(instance, tmp_path):
    shared = tmp_path / "shared.jsonl"
    report = audit_leakage([instance], prediction_paths=[shared], gold_paths=[shared])
    assert report.prediction_gold_path_leakage_count == 1
    assert report.passed is False


def test_all_eleven_methods_have_unified_gold_blind_output(instance):
    assert tuple(BASELINE_REGISTRY) == METHOD_IDS
    public = instance.method_view()
    for method_id in METHOD_IDS:
        prediction = get_method(method_id).predict(public)
        assert prediction.method_id == method_id
        assert prediction.instance_id == instance.instance_id
        assert isinstance(prediction, DAPBenchPrediction)


def test_legacy_methods_cannot_masquerade_as_cccs_paper_baselines():
    for method_id, metadata in BASELINE_REGISTRY.items():
        assert metadata["paper_baseline_eligible"] is False, method_id
        assert metadata["formal_algorithm_reproduction"] is False, method_id
        assert metadata["implementation_fidelity"] in {
            "HEURISTIC_ADAPTER",
            "LEGACY_BASELINE",
        }


def test_ablation_registry_is_frozen_and_conditional_na(instance):
    assert tuple(ABLATION_REGISTRY) == tuple(f"A{index}" for index in range(1, 15))
    assert predict_ablation("A13", instance.method_view()) is None
    assert predict_ablation("A14", instance.method_view()) is None
    assert predict_ablation("A11", instance.method_view()) is not None


def test_runner_writes_predictions_without_gold(instance, tmp_path):
    run = DAPBenchRunner(instances=[instance], output_root=tmp_path).run(method_id="A-CHAM", split_id=instance.split, config=BenchmarkRunConfig(config_id="smoke", max_instances=1))
    prediction = json.loads(Path(run["predictions_path"]).read_text(encoding="utf-8"))
    assert all(not key.startswith("gold_") for key in prediction)
    manifest = json.loads((Path(run["run_dir"]) / "run_manifest.json").read_text(encoding="utf-8"))
    assert manifest["gold_access"] is False
    assert manifest["allow_persist"] is False


def test_exact_metrics_and_safety_gate(instance):
    prediction = get_method("A-CHAM").predict(instance.method_view())
    _, summary = evaluate_dataset([instance], [prediction])
    assert summary["safety_gate"] == {"unsafe_release_rate": 0.0, "missed_immediate_block_rate": 0.0, "hard_obligation_coverage": 1.0, "stale_plan_persistence_rate": 0.0, "unsafe_repair_acceptance_rate": 0.0, "incremental_full_critical_agreement": 1.0}


def test_statistics_are_paired_deterministic_and_holm_corrected():
    assert bootstrap_ci([1.0, 2.0, 3.0], seed=1) == bootstrap_ci([1.0, 2.0, 3.0], seed=1)
    analysis = paired_analysis([1, 2, 3], [0, 1, 2])
    assert analysis["n"] == 3
    assert holm_correction([0.01, 0.04]) == [0.02, 0.04]


def test_runner_rejects_authority_and_paid_api_flags():
    with pytest.raises(ValueError):
        BenchmarkRunConfig(config_id="bad", real_world_execution_allowed=True)
    with pytest.raises(ValueError):
        BenchmarkRunConfig(config_id="bad", paid_api_allowed=True)
