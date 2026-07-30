from __future__ import annotations

from fire_agent_demo.runtime.assurance.repair.candidate_generation import (
    FakeLLMCandidateProposer,
)
from fire_agent_demo.runtime.assurance.repair.config import ScalableSolverConfig
from fire_agent_demo.runtime.assurance.repair.exact_solver import MARPExactSolver
from fire_agent_demo.runtime.assurance.repair.evaluation import compare_methods
from fire_agent_demo.runtime.assurance.repair.scalable_solver import MARPScalableSolver
from tests.assurance.repair_fixtures import make_problem


def test_exact_solver_finds_deterministic_optimal_local_repair():
    problem = make_problem()
    first = MARPExactSolver().solve(problem)
    second = MARPExactSolver().solve(problem)
    assert first.solution.status == "OPTIMAL"
    assert first.solution.candidate_plan["ordered_action_ids"] == [
        "ACT_A",
        "ACT_SAFE",
        "ACT_C",
    ]
    assert first.solution.solution_hash == second.solution.solution_hash
    assert (
        first.solution.objective_value
        == first.solution.solver_statistics["objective_value"]
    )
    assert first.optimality_gap == 0.0
    assert first.solution.objective_value == second.solution.objective_value
    assert first.variables > 0
    assert first.constraints > 0
    assert first.optimality_gap == 0.0


def test_exact_solver_reports_infeasible_when_only_replacement_is_blocked():
    problem = make_problem(blocked=("ACT_SAFE", "ACT_TRAP"))
    result = MARPExactSolver().solve(problem)
    assert result.solution.status == "INFEASIBLE"
    assert result.solution.candidate_plan is None


def test_no_op_and_immediate_block_are_non_mutating_statuses():
    no_op = MARPExactSolver().solve(make_problem(mode="NO_OP")).solution
    block = MARPExactSolver().solve(make_problem(mode="IMMEDIATE_SAFE_BLOCK")).solution
    assert no_op.status in {"NO_REPAIR_REQUIRED", "INVALID_PROBLEM"}
    assert block.status == "BLOCK_ONLY"
    assert block.candidate_plan is None
    assert block.preserved_step_ids == ()
    assert block.removed_step_ids == ()
    assert block.objective_value is None
    assert block.soft_cost_breakdown.total_cost == 0
    assert all(
        row.action_edit_distance is None
        for row in compare_methods(make_problem(mode="IMMEDIATE_SAFE_BLOCK"))
    )


def test_scalable_solver_is_bounded_and_matches_oracle_on_fixture():
    problem = make_problem()
    result = MARPScalableSolver(
        ScalableSolverConfig(beam_width=4, max_depth=3, max_candidates=20)
    ).solve(problem)
    oracle = MARPExactSolver().solve(problem)
    assert result.solution.status == "FEASIBLE"
    assert result.solution.objective_value == oracle.solution.objective_value
    assert result.beam_expansions <= 20
    assert result.subgraph.complete


def test_llm_proposal_cannot_add_catalog_external_action_or_approve_itself():
    problem = make_problem()
    solver = MARPScalableSolver(
        ScalableSolverConfig(llm_enabled=True, max_candidates=10),
        llm_proposer=FakeLLMCandidateProposer((("ACT_A", "ACT_INVENTED", "ACT_C"),)),
    )
    result = solver.solve(problem)
    assert "ACT_INVENTED" not in (result.solution.candidate_plan or {}).get(
        "ordered_action_ids", ()
    )
    assert result.solution.solver_statistics["llm_enabled"] is True
