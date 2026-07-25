from fire_agent_demo.runtime.assurance.pcf import (
    MappingStatus,
    adapt_assurance_certificates_to_commitments,
    adapt_plan_version_to_residual_plan,
)

from .conftest import HASH_A, T0


def test_plan_adapter_maps_only_existing_residual_semantics():
    plan = {
        "plan_id": "PLAN",
        "plan_version_id": "PLAN_V1",
        "completed_step_ids": ["S0"],
        "plan_steps": [
            {"step_id": "S0", "action_id": "A0", "ordinal": 0},
            {"step_id": "S1", "action_id": "A1", "ordinal": 1,
             "predecessor_step_ids": ["S0"], "dependency_step_ids": []},
        ],
    }
    result = adapt_plan_version_to_residual_plan(plan)
    assert result.mapping_status is MappingStatus.PARTIAL
    assert [item.step_id for item in result.mapped_object.remaining_steps] == ["S1"]
    assert [item.step_id for item in result.mapped_object.executed_step_summary] == ["S0"]
    assert "supporter_assignments" in result.unknown_fields
    assert result.mapped_object.release_episode_id is None


def test_certificate_adapter_does_not_equate_verification_and_commitment_lifecycle():
    certificate = {
        "certificate_id": "CERT_A", "certificate_type": "ACTION",
        "plan_id": "PLAN", "action_id": "A1", "plan_step_id": "S1",
        "verification_status": "VERIFIED", "issued_by": "SAFETY_AUTHORITY_A",
        "proof_payload": {}, "provenance": {}, "metadata": {},
        "valid_from": T0, "valid_until": None, "certificate_hash": HASH_A,
    }
    result = adapt_assurance_certificates_to_commitments((certificate,))
    commitment = result.mapped_object[0]
    assert commitment.lifecycle is None
    assert commitment.authority_id == "SAFETY_AUTHORITY_A"
    assert commitment.supporter_id is None
    assert "CertificateLifecycleStatus_as_CommitmentLifecycle" in result.unsupported_fields
    assert any(item.startswith("evidence_source_id") for item in result.unknown_fields)
