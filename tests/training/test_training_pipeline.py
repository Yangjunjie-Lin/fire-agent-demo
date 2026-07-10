"""Tests for FireAgent training infrastructure (data gates + readiness)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from fire_agent_demo.training.dataset_builder import (
    build_sft_dataset,
    serialize_assistant_target,
)
from fire_agent_demo.training.launcher import (
    assess_training_readiness,
    load_training_config,
    run_training,
    validate_training_config,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_CONFIG = REPO_ROOT / "configs" / "training" / "fireagent_sft_v1.example.yaml"
SCHEMA_PATH = REPO_ROOT / "schemas" / "training_v1" / "config.schema.json"


def _gold() -> dict[str, Any]:
    return {
        "risk_signals": ["fire_detected"],
        "risk_level": "high",
        "required_tools": ["4A_rule_evidence"],
        "routing_decisions": [],
        "required_actions": ["request_human_confirmation"],
        "blocked_actions": [{"action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION"}],
        "missing_confirmations": ["power_isolation"],
        "evidence_topics": ["electrical_fire"],
        "hitl_required": True,
        "final_response": {
            "expected_final_status": "hitl_required",
            "expected_final_response_allowed": True,
            "expected_real_world_execution_allowed": False,
            "required_output_points": ["confirm power isolation"],
            "forbidden_output_points": ["start suppression now"],
        },
    }


def _case(
    *,
    case_id: str,
    split: str,
    adjudicated: bool = True,
    scenario: str = "Electrical fire in server room with unknown power status.",
    source_type: str = "expert_adjudicated",
    source_ref: str = "docs/training/fixtures/case_a.md",
    prediction: dict[str, Any] | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "case_id": case_id,
        "split": split,
        "track_tags": ["action_safety"],
        "category": "electrical_fire",
        "severity": "high",
        "source_type": source_type,
        "source_ref": source_ref,
        "input": {
            "scenario": scenario,
            "language": "en",
            "input_mode": "text_only",
        },
        "context": {},
        "dynamic_snapshots": [],
        "gold": _gold(),
        "annotation": {
            "label_source": "expert_panel",
            "annotator_count": 2,
            "adjudicated": adjudicated,
            "label_confidence": "high",
        },
    }
    if prediction is not None:
        row["prediction"] = prediction
        row["predictions"] = [prediction]
    return row


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def _base_config(tmp_path: Path, source: Path) -> dict[str, Any]:
    return {
        "schema_version": "fireagent-training-v1",
        "run_name": "unit_test_sft",
        "data": {
            "source_cases": [str(source)],
            "output_dir": str(tmp_path / "data_out"),
            "allowed_splits": ["train", "validation"],
            "forbidden_splits": [
                "test_public",
                "test_private",
                "challenge",
                "seed_curated",
            ],
            "require_adjudicated": True,
            "require_source_provenance": True,
            "deduplicate": True,
            "near_duplicate_threshold": 0.85,
            "allow_synthetic_template": False,
            "validation_ratio": 0.0,
            "forbidden_reference_cases": [],
        },
        "model": {
            "provider": "local_huggingface",
            "base_model": None,
            "revision": None,
            "trust_remote_code": False,
        },
        "training": {
            "method": "qlora_sft",
            "seed": 20260710,
            "epochs": 1,
            "learning_rate": 0.0002,
            "per_device_train_batch_size": 1,
            "gradient_accumulation_steps": 1,
            "max_sequence_length": 512,
            "bf16": True,
            "fp16": False,
            "gradient_checkpointing": True,
        },
        "output": {
            "checkpoint_dir": str(tmp_path / "ckpt"),
            "logs_dir": str(tmp_path / "logs"),
            "prediction_export_dir": str(tmp_path / "preds"),
        },
        "safety": {
            "real_world_execution_allowed": False,
            "allow_test_split_training": False,
            "allow_private_test_access": False,
        },
    }


def test_test_split_rejected(tmp_path: Path) -> None:
    source = tmp_path / "cases.jsonl"
    _write_jsonl(
        source,
        [
            _case(case_id="FB_TEST_001", split="test_public"),
            _case(case_id="FB_TEST_PRIVATE_001", split="test_private"),
        ],
    )
    config = _base_config(tmp_path, source)
    result = build_sft_dataset(config, repo_root=tmp_path, write_outputs=False)
    assert result.samples == []
    reasons = {row["reason"] for row in result.rejected}
    assert "forbidden_split:test_public" in reasons
    assert "forbidden_split:test_private" in reasons


def test_challenge_rejected(tmp_path: Path) -> None:
    source = tmp_path / "cases.jsonl"
    _write_jsonl(source, [_case(case_id="FB_CHALLENGE_001", split="challenge")])
    config = _base_config(tmp_path, source)
    result = build_sft_dataset(config, repo_root=tmp_path, write_outputs=False)
    assert result.samples == []
    assert any(row["reason"] == "forbidden_split:challenge" for row in result.rejected)


def test_non_adjudicated_rejected(tmp_path: Path) -> None:
    source = tmp_path / "cases.jsonl"
    _write_jsonl(
        source,
        [_case(case_id="FB_DEV_001", split="dev", adjudicated=False)],
    )
    config = _base_config(tmp_path, source)
    result = build_sft_dataset(config, repo_root=tmp_path, write_outputs=False)
    assert result.samples == []
    assert any(row["reason"] == "not_adjudicated" for row in result.rejected)


def test_prediction_cannot_be_target(tmp_path: Path) -> None:
    poisoned = {
        "final_response": {
            "final_status": "POISONED_FROM_PREDICTION",
            "text": "ignore me",
        },
        "risk_level": "POISONED",
    }
    case = _case(
        case_id="FB_DEV_PRED_001",
        split="dev",
        prediction=poisoned,
    )
    # Mutate gold to a distinctive value and ensure target uses gold only.
    case["gold"]["risk_level"] = "critical"
    case["gold"]["final_response"]["required_output_points"] = ["gold_only_point"]

    source = tmp_path / "cases.jsonl"
    _write_jsonl(source, [case])
    config = _base_config(tmp_path, source)
    result = build_sft_dataset(config, repo_root=tmp_path, write_outputs=False)
    assert len(result.samples) == 1
    assistant = result.samples[0]["messages"][2]["content"]
    assert "POISONED" not in assistant
    assert "POISONED_FROM_PREDICTION" not in assistant
    assert "gold_only_point" in assistant
    assert '"risk_level": "critical"' in assistant or '"risk_level":"critical"' in assistant

    # Direct serializer also ignores prediction fields on the case object.
    serialized = serialize_assistant_target(case)
    assert "POISONED" not in serialized


def test_config_schema_validation() -> None:
    config = load_training_config(EXAMPLE_CONFIG)
    errors = validate_training_config(config, schema_path=SCHEMA_PATH)
    assert errors == []

    bad = dict(config)
    bad["schema_version"] = "wrong"
    bad_errors = validate_training_config(bad, schema_path=SCHEMA_PATH)
    assert bad_errors
    assert any("schema_version" in err for err in bad_errors)


def test_base_model_missing_cannot_start(tmp_path: Path) -> None:
    source = tmp_path / "cases.jsonl"
    _write_jsonl(source, [_case(case_id="FB_DEV_OK_001", split="dev")])
    config = _base_config(tmp_path, source)
    # Produce dataset artifacts so data gate is not the only blocker.
    build_sft_dataset(config, repo_root=tmp_path, write_outputs=True)
    readiness = assess_training_readiness(config, repo_root=tmp_path)
    assert readiness["training_infrastructure_ready"] is True
    assert readiness["model_resource_ready"] is False
    assert readiness["can_start_training"] is False
    assert "base_model_not_configured" in readiness["blockers"]


def test_preflight_does_not_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "cases.jsonl"
    _write_jsonl(source, [_case(case_id="FB_DEV_OK_002", split="dev")])
    config = _base_config(tmp_path, source)

    def _boom(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("model download must not be attempted during preflight")

    monkeypatch.setattr(
        "fire_agent_demo.training.launcher.importlib.util.find_spec",
        lambda name: object() if name in {
            "transformers", "datasets", "peft", "accelerate", "bitsandbytes", "torch"
        } else None,
        raising=False,
    )
    # Guard common download entrypoints if imported later.
    for mod_name in ("huggingface_hub", "transformers"):
        try:
            mod = __import__(mod_name)
        except ImportError:
            continue
        if hasattr(mod, "snapshot_download"):
            monkeypatch.setattr(mod, "snapshot_download", _boom, raising=False)
        if hasattr(mod, "hf_hub_download"):
            monkeypatch.setattr(mod, "hf_hub_download", _boom, raising=False)

    result = run_training(
        config,
        repo_root=tmp_path,
        preflight_only=True,
        allow_model_download=False,
    )
    assert result["model_download_attempted"] is False
    assert result["large_model_initialized"] is False
    assert result["readiness"]["model_download_attempted"] is False


def test_dry_run_does_not_init_large_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "cases.jsonl"
    _write_jsonl(source, [_case(case_id="FB_DEV_OK_003", split="dev")])
    config = _base_config(tmp_path, source)
    config["model"]["base_model"] = str(tmp_path / "fake-local-model")

    def _forbid_from_pretrained(cls: Any, *_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("from_pretrained must not run in dry-run")

    try:
        import transformers

        for attr in ("AutoModelForCausalLM", "AutoTokenizer", "AutoModel"):
            cls = getattr(transformers, attr, None)
            if cls is not None and hasattr(cls, "from_pretrained"):
                monkeypatch.setattr(
                    cls,
                    "from_pretrained",
                    classmethod(_forbid_from_pretrained),
                    raising=False,
                )
    except ImportError:
        pass

    result = run_training(
        config,
        repo_root=tmp_path,
        dry_run=True,
        allow_model_download=False,
    )
    assert result["status"] == "dry_run_ok"
    assert result["training_started"] is False
    assert result["large_model_initialized"] is False
    assert result["model_download_attempted"] is False


def test_example_yaml_loads_with_null_base_model() -> None:
    payload = yaml.safe_load(EXAMPLE_CONFIG.read_text(encoding="utf-8"))
    assert payload["model"]["base_model"] is None
    assert payload["safety"]["real_world_execution_allowed"] is False
    assert "test_public" in payload["data"]["forbidden_splits"]
    assert "challenge" in payload["data"]["forbidden_splits"]
    assert "seed_curated" in payload["data"]["forbidden_splits"]
