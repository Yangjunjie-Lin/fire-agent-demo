from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.pcf import FullCertificationHistory, PCFContractError


def test_full_history_is_immutable_strict_and_json_round_trips(history):
    restored = FullCertificationHistory.from_dict(history.to_dict())
    assert restored == history
    with pytest.raises(Exception):
        history.history_id = "CHANGED"
    payload = history.to_dict()
    payload["unexpected"] = True
    with pytest.raises(PCFContractError, match="unknown fields"):
        FullCertificationHistory.from_dict(payload)


def test_history_rejects_dangling_commitment_dependency(history):
    obligation = replace(
        history.residual_plan.open_preconditions[0],
        required_commitment_ids=("MISSING",),
    )
    plan = replace(history.residual_plan, open_preconditions=(obligation,))
    with pytest.raises(PCFContractError, match="dangling commitment"):
        replace(history, residual_plan=plan)
