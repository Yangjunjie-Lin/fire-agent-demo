"""Frozen prediction bundles must fail closed if mutated during validation."""

from __future__ import annotations

import json
from pathlib import Path
from unittest import mock

import pytest

from fire_agent_demo.shared.evaluation_contracts import sha256_json
from scripts.evaluation.external.deepeval.validate_prediction_bundle import (
    validate_prediction_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_PATH = (
    REPO_ROOT / "tests" / "fixtures" / "evaluation" / "frozen_prediction_bundle_v1.json"
)


def test_bundle_sha_change_during_validation_is_detected(
    tmp_path: Path, monkeypatch
) -> None:
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    bundle = tmp_path / "bundle.json"
    bundle.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def mutating_load(path, **kwargs):
        from fire_agent_demo.shared.evaluation_contracts import load_bundle

        loaded = load_bundle(path, **kwargs)
        # Mutate the on-disk bundle after the start SHA was captured by the
        # validator, simulating an in-flight write.
        tampered = dict(payload)
        tampered["predictions"] = list(tampered["predictions"])
        tampered["predictions"][0] = dict(tampered["predictions"][0])
        tampered["predictions"][0]["actual_output"] = "mutated-during-validate"
        tampered["predictions_sha256"] = sha256_json(tampered["predictions"])
        Path(path).write_text(
            json.dumps(tampered, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return loaded

    # Other tests may have already imported runtime stages in-process.
    monkeypatch.setattr(
        "scripts.evaluation.external.deepeval.validate_prediction_bundle.refuse_forbidden_imports",
        lambda: None,
    )
    with mock.patch(
        "scripts.evaluation.external.deepeval.validate_prediction_bundle.load_bundle",
        side_effect=mutating_load,
    ):
        with pytest.raises(RuntimeError, match="changed during validation"):
            validate_prediction_bundle(bundle=bundle)


def test_config_disallows_prediction_mutation() -> None:
    import yaml

    config = yaml.safe_load(
        (
            REPO_ROOT / "configs" / "evaluation" / "external_deepeval_v1.yaml"
        ).read_text(encoding="utf-8")
    )
    assert config["execution"]["prediction_mutation_allowed"] is False
    assert config["safety"]["allow_judge_to_modify_prediction"] is False
