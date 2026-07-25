from copy import deepcopy
from pathlib import Path

import yaml

from fire_agent_demo.research.a_cham_cccs.research_contract import (
    load_contract,
    validate_contract,
)


def test_frozen_contract_is_valid_and_does_not_claim_proofs():
    result = validate_contract()
    assert result.valid, result.errors
    assert result.theorem_targets
    assert set(result.theorem_targets.values()) == {"NOT_IMPLEMENTED"}


def test_contract_rejects_test_to_proof_promotion(tmp_path: Path):
    payload = deepcopy(load_contract())
    payload["theorem_targets"]["CONTEXTUAL_BEHAVIOURAL_EXACTNESS"] = "MECHANISED_PROOF"
    path = tmp_path / "invalid.yaml"
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    result = validate_contract(path)
    assert not result.valid
    assert any("initial CCCS v1 theorem targets" in item for item in result.errors)

