from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.pcf import PCFContractError, ProofCommitment

from .conftest import make_commitment


def test_commitment_is_typed_strict_and_round_trips():
    commitment = make_commitment()
    assert ProofCommitment.from_dict(commitment.to_dict()) == commitment
    with pytest.raises(PCFContractError):
        replace(commitment, future_mutable_fields=("not_currently_mutable",))


def test_commitment_rejects_empty_identity_and_arbitrary_boolean_bit():
    payload = make_commitment().to_dict()
    payload["supporter_id"] = ""
    with pytest.raises(PCFContractError):
        ProofCommitment.from_dict(payload)
    payload = make_commitment().to_dict()
    payload["commitment_bit"] = True
    with pytest.raises(PCFContractError, match="unknown fields"):
        ProofCommitment.from_dict(payload)
