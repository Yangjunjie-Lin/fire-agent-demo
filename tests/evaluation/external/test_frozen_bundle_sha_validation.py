"""SHA validation failure cases for FrozenPredictionBundle consumption."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fire_agent_demo.shared.evaluation_contracts import (
    load_bundle,
    sha256_file,
    sha256_json,
    validate_bundle,
    verify_file_sha256,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_PATH = (
    REPO_ROOT / "tests" / "fixtures" / "evaluation" / "frozen_prediction_bundle_v1.json"
)


def _fixture_payload() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_predictions_sha256_mismatch_fails() -> None:
    payload = _fixture_payload()
    payload["predictions_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="predictions_sha256"):
        validate_bundle(payload)


def test_tampered_prediction_content_fails() -> None:
    payload = _fixture_payload()
    payload["predictions"][0]["actual_output"] = "tampered output"
    with pytest.raises(ValueError, match="predictions_sha256"):
        validate_bundle(payload)


def test_verify_file_sha256_mismatch(tmp_path: Path) -> None:
    target = tmp_path / "cases.json"
    target.write_text('[{"case_id":"FPB_CASE_001"}]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        verify_file_sha256(target, "f" * 64)


def test_cases_path_sha_mismatch_fails(tmp_path: Path) -> None:
    payload = _fixture_payload()
    cases = tmp_path / "cases.json"
    cases.write_text('[{"case_id":"FPB_CASE_001"}]\n', encoding="utf-8")
    assert sha256_file(cases) != payload["cases_sha256"]
    with pytest.raises(ValueError, match="sha256 mismatch"):
        validate_bundle(payload, cases_path=cases)


def test_expected_predictions_path_sha_mismatch_fails(tmp_path: Path) -> None:
    payload = _fixture_payload()
    predictions_file = tmp_path / "predictions.json"
    predictions_file.write_text(
        json.dumps(payload["predictions"], ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    # File bytes differ from canonical predictions_sha256 (embedded array hash).
    assert sha256_file(predictions_file) != payload["predictions_sha256"]
    with pytest.raises(ValueError, match="sha256 mismatch"):
        validate_bundle(payload, expected_predictions_path=predictions_file)


def test_cases_path_accepts_matching_sha(tmp_path: Path) -> None:
    payload = _fixture_payload()
    cases_payload = [{"case_id": "FPB_CASE_001"}, {"case_id": "FPB_CASE_002"}]
    cases = tmp_path / "cases.json"
    # Write exact canonical JSON bytes so file SHA matches cases_sha256.
    cases.write_bytes(
        json.dumps(
            cases_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    assert sha256_file(cases) == payload["cases_sha256"]
    assert sha256_json(cases_payload) == payload["cases_sha256"]
    validated = validate_bundle(payload, cases_path=cases)
    assert validated["cases_sha256"] == payload["cases_sha256"]


def test_load_bundle_rejects_corrupt_fixture_copy(tmp_path: Path) -> None:
    payload = _fixture_payload()
    payload["dataset_sha256"] = "not-a-sha"
    corrupt = tmp_path / "corrupt_bundle.json"
    corrupt.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError):
        load_bundle(corrupt)
