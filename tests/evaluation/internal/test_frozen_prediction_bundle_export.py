"""Basic load/validate tests for FrozenPredictionBundle fixture export."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.shared.evaluation_contracts import (
    PRODUCER_SUITE_INTERNAL,
    SCHEMA_VERSION,
    FrozenPredictionBundle,
    load_bundle,
    sha256_json,
    validate_bundle,
    write_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_PATH = (
    REPO_ROOT / "tests" / "fixtures" / "evaluation" / "frozen_prediction_bundle_v1.json"
)


def test_fixture_exists_and_is_minimal() -> None:
    assert FIXTURE_PATH.is_file()
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    assert payload["schema_version"] == SCHEMA_VERSION
    assert payload["producer_suite"] == PRODUCER_SUITE_INTERNAL
    assert 1 <= len(payload["predictions"]) <= 2


def test_load_and_validate_fixture() -> None:
    loaded = load_bundle(FIXTURE_PATH)
    assert isinstance(loaded, dict)
    validated = validate_bundle(loaded)
    assert validated["bundle_id"] == "frozen_prediction_bundle_fixture_v1"
    assert validated["real_world_execution_allowed"] is False
    assert validated["allow_persist"] is False
    assert validated["predictions_sha256"] == sha256_json(validated["predictions"])


def test_load_bundle_as_object() -> None:
    bundle = load_bundle(FIXTURE_PATH, as_object=True)
    assert isinstance(bundle, FrozenPredictionBundle)
    assert bundle.producer_suite == PRODUCER_SUITE_INTERNAL
    assert bundle.agent_provider_id == "fixture-agent-provider"
    assert len(bundle.predictions) == 2


def test_write_bundle_roundtrip(tmp_path: Path) -> None:
    source = load_bundle(FIXTURE_PATH)
    out = tmp_path / "roundtrip.json"
    write_bundle(out, source)
    again = load_bundle(out)
    assert again["bundle_id"] == source["bundle_id"]
    assert again["predictions_sha256"] == source["predictions_sha256"]


def test_rejects_wrong_producer_suite() -> None:
    payload = load_bundle(FIXTURE_PATH)
    payload["producer_suite"] = "external_deepeval"
    with pytest.raises(ValueError, match="producer_suite"):
        validate_bundle(payload)


def test_rejects_real_world_execution_allowed() -> None:
    payload = load_bundle(FIXTURE_PATH)
    payload["real_world_execution_allowed"] = True
    with pytest.raises(ValueError, match="real_world_execution_allowed"):
        validate_bundle(payload)
