from __future__ import annotations

import pytest

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.repair.errors import MARPCompilationError
from fire_agent_demo.runtime.assurance.repair.problem import MARPProblemCompiler
from tests.assurance.prompt3_fixtures import (
    FIXED_TIME,
    make_runtime_result,
    make_state_input,
)


def test_problem_compiler_maps_local_scope_and_invalidated_actions(assurance_db):
    base = DependencyCompilationService(
        assurance_db, clock=lambda: FIXED_TIME
    ).compile_and_persist(make_runtime_result(), state_input=make_state_input())
    plan = base.initial_bundle.plan_version
    affected = plan.plan_steps[-1]["step_id"]
    problem = MARPProblemCompiler().compile(
        mode_decision={
            "decision_id": "MODE_TEST",
            "selected_mode": "LOCAL_REPAIR",
            "affected_plan_step_ids": [affected],
            "affected_obligation_ids": ["OBL_TEST"],
            "critical_cut_hits": [],
            "dominator_hits": [],
            "hard_invariant_violations": [],
            "local_repair_feasibility": {
                "hard_obligations_to_restore": ["OBL_TEST"],
                "required_hitl": [],
            },
            "decision_hash": "decision-hash",
        },
        invalidation_result={
            "event": {"event_id": "EVENT_TEST"},
            "propagation_run_id": "PROP_TEST",
            "affected_plan_step_ids": [affected],
            "invalidated_obligation_ids": ["OBL_TEST"],
            "dependency_completeness_assumption_satisfied": True,
            "graph_fingerprint_after": base.actah_graph.fingerprint(),
            "propagation_hash": "propagation-hash",
        },
        original_plan=plan,
        action_catalog=base.initial_bundle.normalized_result.action_catalog,
        current_snapshot=base.initial_bundle.state_snapshot,
        dependency_compilation_hash=base.compilation.compilation_hash,
        created_at=FIXED_TIME,
    )
    assert problem.mode == "LOCAL_REPAIR"
    assert problem.mutable_step_ids == (affected,)
    assert set(problem.preserved_step_ids) == {plan.plan_steps[0]["step_id"]}
    assert problem.completeness_status == "COMPLETE"
    assert len(problem.problem_hash) == 64


def test_problem_compiler_fails_closed_on_cross_version_reference(assurance_db):
    base = DependencyCompilationService(
        assurance_db, clock=lambda: FIXED_TIME
    ).compile_and_persist(make_runtime_result(), state_input=make_state_input())
    plan = base.initial_bundle.plan_version
    with pytest.raises(MARPCompilationError, match="different PlanVersion"):
        MARPProblemCompiler().compile(
            mode_decision={
                "decision_id": "MODE_WRONG_PLAN",
                "selected_mode": "NO_OP",
                "plan_version_id": "PLANV_WRONG",
            },
            invalidation_result={
                "event_id": "EVENT_WRONG_PLAN",
                "propagation_run_id": "PROP_WRONG_PLAN",
                "dependency_completeness_assumption_satisfied": True,
            },
            original_plan=plan,
            action_catalog=base.initial_bundle.normalized_result.action_catalog,
            current_snapshot=base.initial_bundle.state_snapshot,
        )


def test_problem_compiler_marks_missing_snapshot_incomplete_and_does_not_charge_existing_support(
    assurance_db,
):
    base = DependencyCompilationService(
        assurance_db, clock=lambda: FIXED_TIME
    ).compile_and_persist(make_runtime_result(), state_input=make_state_input())
    plan = base.initial_bundle.plan_version
    catalog = [
        dict(item) for item in base.initial_bundle.normalized_result.action_catalog
    ]
    catalog[0]["supporting_evidence_chunk_ids"] = ["EVIDENCE_ALREADY_VALID"]
    catalog[0]["supporting_state_ids"] = ["STATE_ALREADY_VALID"]
    problem = MARPProblemCompiler().compile(
        mode_decision={"decision_id": "MODE_NO_SNAPSHOT", "selected_mode": "NO_OP"},
        invalidation_result={
            "event_id": "EVENT_NO_SNAPSHOT",
            "propagation_run_id": "PROP_NO_SNAPSHOT",
            "dependency_completeness_assumption_satisfied": True,
        },
        original_plan=plan,
        action_catalog=catalog,
        current_snapshot=None,
    )
    assert problem.completeness_status == "INCOMPLETE"
    assert problem.candidate_actions[0].required_evidence == ()
    assert problem.candidate_actions[0].required_state == ()
