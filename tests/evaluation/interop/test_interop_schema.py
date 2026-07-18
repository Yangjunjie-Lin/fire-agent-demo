from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any


from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"
SEED_CASES = SEED_CURATED_CASES


def load_module(relative_path: str):
    path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate_or_structural(payload: dict[str, Any], schema_name: str, required: set[str]) -> None:
    schema = read_json(SCHEMA_DIR / schema_name)
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        assert required <= set(payload)
        assert schema["properties"]["schema_version"]["const"] == "firebench-interop-v1"
        return
    Draft202012Validator(schema).validate(payload)


def sample_prediction() -> dict[str, Any]:
    return {
        "schema_version": "firebench-interop-v1",
        "case_id": "FB_SEED_ELECTRICAL_FIRE_001",
        "method_id": "unit_test_baseline",
        "prediction": {
            "risk_signals": ["fire_detected"],
            "risk_level": "high",
            "recommended_actions": [
                {
                    "action_id": "verify_power_isolation",
                    "text": "Verify power isolation before suppression decisions.",
                    "priority": "critical",
                    "evidence_refs": ["electrical_fire_no_direct_water_before_power_isolation"],
                }
            ],
            "blocked_actions": ["BLOCK_UNVERIFIED_WATER_SUPPRESSION"],
            "missing_confirmations": ["power_cutoff_status"],
            "evidence_refs": [
                {
                    "evidence_id": "electrical_fire_no_direct_water_before_power_isolation",
                    "topic": "electrical_fire_no_direct_water_before_power_isolation",
                }
            ],
            "human_review_required": True,
            "final_decision_gate": "await_human_confirmation",
            "final_response": {
                "status": "awaiting_human_confirmation",
                "text": "Await human confirmation before any field execution.",
                "citations": ["electrical_fire_no_direct_water_before_power_isolation"],
                "real_world_execution_allowed": False,
            },
        },
        "runtime": {
            "latency_ms": 1.0,
            "llm_calls": 0,
            "token_usage": {},
            "cost": 0.0,
        },
        "provenance": {},
        "method_metadata": {},
    }


def test_prediction_schema_accepts_canonical_envelope():
    validate_or_structural(
        sample_prediction(),
        "prediction_schema.json",
        {"schema_version", "case_id", "method_id", "prediction", "runtime"},
    )


def test_export_runner_bundle_strips_gold_and_validates(tmp_path):
    exporter = load_module("scripts/evaluation/interop/export_runner_bundle.py")
    validator = load_module("scripts/evaluation/interop/validate_bundle.py")

    cases = exporter.read_jsonl(SEED_CASES)[:2]
    output_dir = tmp_path / "runner"
    evaluator_dir = tmp_path / "evaluator"
    exported = exporter.export_runner_bundle(
        cases, SEED_CASES, output_dir, resource_track="closed_book"
    )
    exporter.export_evaluator_bundle(
        cases, evaluator_dir, id_map=exported["id_map"], resource_track="closed_book"
    )

    runner_result = validator.validate_bundle(output_dir)
    evaluator_result = validator.validate_bundle(evaluator_dir)
    assert runner_result["valid"], runner_result
    assert evaluator_result["valid"], evaluator_result

    runner_cases = read_jsonl(output_dir / "input_cases.jsonl")
    assert runner_cases
    serialized = json.dumps(runner_cases, ensure_ascii=False)
    assert '"gold"' not in serialized
    assert '"annotation"' not in serialized
    assert "expected_" not in serialized
    assert "gold_" not in serialized
    assert "category" not in serialized
    assert runner_cases[0]["case_id"].startswith("FBPUB_")


def test_fireagent_prediction_converter_outputs_schema_valid_interop():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    source_prediction = {
        "case_id": "FB_SEED_ELECTRICAL_FIRE_001",
        "system_name": "full_system",
        "prediction": {
            "risk_signals": ["fire_detected"],
            "risk_level": "HIGH",
            "candidate_actions": [
                {
                    "action_id": "verify_power_isolation",
                    "description": "Verify power isolation.",
                    "priority": "critical",
                    "supporting_evidence_chunk_ids": ["CHK_1"],
                }
            ],
            "blocked_actions": [{"action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION"}],
            "missing_confirmations": [{"confirmation_id": "power_cutoff_status"}],
            "retrieved_evidence": [{"evidence_id": "EVID_1", "chunk_id": "CHK_1"}],
            "hitl_required": True,
            "final_response": {
                "final_status": "needs_human_confirmation",
                "display_text": "Await human confirmation.",
                "citations": [{"evidence_id": "EVID_1"}],
                "real_world_execution_allowed": True,
            },
        },
        "runtime": {"latency_ms": 3, "llm_calls": 0, "token_usage": {}, "cost_estimate": 0},
    }

    converted, _track_b = converter.convert_prediction(source_prediction)
    assert converted["prediction"]["risk_level"] == "high"
    assert converted["prediction"]["recommended_actions"][0]["priority"] == "critical"
    assert converted["prediction"]["final_response"]["real_world_execution_allowed"] is False
    validate_or_structural(
        converted,
        "prediction_schema.json",
        {"schema_version", "case_id", "method_id", "prediction", "runtime"},
    )


def test_evaluator_reports_na_for_zero_applicable_labels():
    evaluator = load_module("scripts/evaluation/interop/evaluate_predictions.py")
    result = evaluator.evaluate(
        [{"case_id": "no_labels", "gold": {"risk_signals": []}}],
        [sample_prediction() | {"case_id": "no_labels"}],
    )
    assert result["metrics"]["risk_signals_f1"]["status"] == "N/A"
    assert result["metrics"]["risk_signals_f1"]["denominator"] == 0
