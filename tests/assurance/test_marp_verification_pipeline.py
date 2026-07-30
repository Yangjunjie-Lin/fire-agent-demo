from __future__ import annotations

from dataclasses import replace

from fire_agent_demo.runtime.assurance.repair.verification import (
    CandidateVerificationPipeline,
    RepairVerificationContext,
)
from tests.assurance.repair_fixtures import NOW, action_catalog, make_problem, proofs


def _context(
    problem,
    *,
    safety="approved_with_confirmation",
    hitl="human_confirmed",
    final="released_with_disclosures",
):
    catalog = action_catalog(problem)
    return RepairVerificationContext(
        scene_id=problem.scene_id,
        incident_id=problem.incident_id,
        plan_id="PLAN_REPAIR_FIXTURE",
        action_catalog=catalog,
        evidence_registry={
            "schema_version": "evidence-registry-v2",
            "confirmations": [
                {
                    "confirmation_id": "CONFIRM_SAFE",
                    "status": "confirmed",
                    "completed": True,
                }
            ],
        },
        incident={},
        risk_assessment={
            "risk_level": "medium",
            "risk_severity_score": 0.2,
            "confidence_score": 0.9,
        },
        decision_envelope={
            "mandatory_actions": ["ACT_A", "ACT_C"],
            "forbidden_action_ids": [],
            "mandatory_blocked_actions": [{"blocked_action_id": "ACT_TRAP"}],
            "mandatory_confirmation_ids": ["CONFIRM_SAFE"],
        },
        canonical_input={"scenario": "fixture"},
        routing_plan={},
        blocked_actions=({"blocked_action_id": "ACT_TRAP"},),
        proof_records=proofs(problem),
        human_responses={"CONFIRM_SAFE": True},
        safety_adapter=lambda payload: {
            "schema_version": "safety-decision-v2",
            "decision_status": safety,
            "status": safety,
            "safety_approved_actions": payload["agent_brain"]["candidate_actions"]
            if safety == "approved"
            else [],
            "conditionally_approved_actions": payload["agent_brain"][
                "candidate_actions"
            ]
            if safety == "approved_with_confirmation"
            else [],
            "blocked_actions": [],
            "blocked_actions_enforced": [],
            "required_confirmations": [{"confirmation_id": "CONFIRM_SAFE"}],
            "requires_human_confirmation": safety == "approved_with_confirmation",
            "real_world_execution_allowed": False,
        },
        hitl_adapter=lambda _safety, _responses: {
            "status": hitl,
            "hitl_status": hitl,
            "real_world_execution_allowed": False,
        },
        final_gate_adapter=lambda **_kwargs: {
            "schema_version": "final-gate-decision-v3",
            "release_status": final,
            "final_status": final,
            "action_briefing_released": final
            in {"released", "released_with_disclosures"},
            "real_world_execution_allowed": False,
        },
        clock=lambda: NOW,
    )


def _plan():
    return {
        "ordered_action_ids": ["ACT_A", "ACT_SAFE", "ACT_C"],
        "dependencies": [
            {"action_id": "ACT_SAFE", "depends_on": ["ACT_A"]},
            {"action_id": "ACT_C", "depends_on": ["ACT_SAFE"]},
        ],
    }


def test_all_authority_gates_pass_for_valid_stubbed_candidate():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem, candidate_plan=_plan(), context=_context(problem)
    )
    assert result.accepted
    assert result.escp_status == "PASSED"
    assert result.release_eligibility


def test_safety_deny_cannot_be_overridden_by_hitl_or_final_gate():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem,
        candidate_plan=_plan(),
        context=_context(problem, safety="blocked"),
    )
    assert not result.accepted
    assert "SAFETY_DENY" in result.rejection_reasons


def test_hitl_pending_is_not_release_eligible():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem,
        candidate_plan=_plan(),
        context=_context(problem, hitl="awaiting_human_confirmation"),
    )
    assert not result.accepted
    assert not result.release_eligibility


def test_final_gate_deny_cannot_be_overridden():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem,
        candidate_plan=_plan(),
        context=_context(problem, final="blocked_by_integrity"),
    )
    assert not result.accepted
    assert result.final_gate_status == "blocked_by_integrity"


def test_catalog_external_candidate_is_rejected_before_authority_acceptance():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem,
        candidate_plan={
            "ordered_action_ids": ["ACT_A", "ACT_INVENTED", "ACT_C"],
            "dependencies": [],
        },
        context=_context(problem),
    )
    assert not result.accepted
    assert result.catalog_status == "REJECTED"


def test_pending_state_refresh_requirement_is_not_treated_as_refresh_success():
    problem = make_problem()
    problem = replace(
        problem,
        state_constraints=(
            {"state_id": "STATE_SAFE", "status": "UNKNOWN", "hard": True},
        ),
        problem_hash="",
    )
    result = CandidateVerificationPipeline().verify(
        problem=problem, candidate_plan=_plan(), context=_context(problem)
    )
    assert not result.accepted
    assert result.hard_constraint_status == "PENDING"
