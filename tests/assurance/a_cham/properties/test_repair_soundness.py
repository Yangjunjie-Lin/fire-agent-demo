from __future__ import annotations

from fire_agent_demo.runtime.assurance.repair.verification import CandidateVerificationPipeline
from tests.assurance.repair_fixtures import make_problem
from tests.assurance.test_marp_verification_pipeline import _context, _plan


def test_accepted_implies_all_authorities_and_hard_obligations_pass():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem,
        candidate_plan=_plan(),
        context=_context(problem),
    )
    assert result.accepted
    assert result.hard_constraint_status == "PASSED"
    assert result.escp_status == "PASSED"
    assert result.safety_status in {"approved", "approved_with_confirmation"}
    assert result.hitl_status in {
        "human_confirmed",
        "human_confirmation_not_required",
    }
    assert result.final_gate_status in {"released", "released_with_disclosures"}
    assert result.release_eligibility


def test_final_gate_rejection_is_not_accepted():
    problem = make_problem()
    result = CandidateVerificationPipeline().verify(
        problem=problem,
        candidate_plan=_plan(),
        context=_context(problem, final="blocked_by_integrity"),
    )
    assert not result.accepted
    assert not result.release_eligibility
