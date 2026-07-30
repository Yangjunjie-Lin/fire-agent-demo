from copy import deepcopy
from pathlib import Path

import yaml

from fire_agent_demo.research.a_cham_cccs.research_contract import (
    load_theorem_evidence_registry,
    validate_frozen_research_contract,
    validate_theorem_evidence_registry,
)


def test_frozen_contract_and_mutable_evidence_are_independently_validated():
    assert validate_frozen_research_contract().valid
    result = validate_theorem_evidence_registry()
    assert result.valid, result.errors
    assert result.statuses["CERTIFICATE_FEATURE_ADEQUACY"] == "EXHAUSTIVELY_CHECKED_BOUNDED"


def test_registry_rejects_missing_evidence_and_test_to_proof_promotion(tmp_path: Path):
    payload = deepcopy(load_theorem_evidence_registry())
    entry = next(item for item in payload["entries"] if item["theorem_target"] == "CERTIFICATE_FEATURE_ADEQUACY")
    entry["tests"] = ["tests/research/a_cham_cccs/absent.py"]
    entry["status"] = "MANUALLY_PROVED"
    path = tmp_path / "evidence.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    result = validate_theorem_evidence_registry(path)
    assert not result.valid
    assert any("missing evidence" in item or "proof document" in item for item in result.errors)


def test_any_unimplemented_target_may_be_refuted(tmp_path: Path):
    payload = deepcopy(load_theorem_evidence_registry())
    entry = next(item for item in payload["entries"] if item["theorem_target"] == "PROPER_CUT_SYMBOLIC_SEPARATION")
    entry["status"] = "REFUTED"
    path = tmp_path / "evidence.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    assert validate_theorem_evidence_registry(path).valid
