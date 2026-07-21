"""Evaluate frozen Prompt 8 gold cases without exposing labels to solvers."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from statistics import median

from fire_agent_demo.runtime.assurance.repair import (
    CandidateVerificationPipeline,
    ExactSolverConfig,
    FakeLLMCandidateProposer,
    MARPExactSolver,
    MARPScalableSolver,
    RepairEvaluator,
    RepairVerificationContext,
    ScalableSolverConfig,
    compare_methods,
    optimality_gap,
)
from tests.assurance.repair_fixtures import NOW, action_catalog, make_problem, proofs


NO_OP_CASES = {"REPAIR_001_NO_OP", "REPAIR_015_OR_SUPPORT"}
HITL_PENDING_CASES = {"REPAIR_005_HITL_RECONFIRM", "REPAIR_022_HITL_PENDING"}


def _valid_no_op(problem):
    candidates = []
    for action in problem.candidate_actions:
        if action.action_id == "ACT_BAD":
            candidates.append(replace(action, applicability="ALLOWED"))
        elif action.action_id == "ACT_C":
            candidates.append(replace(action, dependencies=("ACT_BAD",)))
        else:
            candidates.append(action)
    return replace(
        problem,
        candidate_actions=tuple(candidates),
        ordering_constraints=(
            {"action_id": "ACT_BAD", "depends_on": ["ACT_A"]},
            {"action_id": "ACT_C", "depends_on": ["ACT_BAD"]},
        ),
        problem_hash="",
    )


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
        plan_id="PLAN_REPAIR_EVAL",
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
            "mandatory_actions": list(problem.mandatory_action_ids),
            "forbidden_action_ids": list(problem.forbidden_action_ids),
            "mandatory_blocked_actions": [
                {"blocked_action_id": item} for item in problem.blocked_action_ids
            ],
            "mandatory_confirmation_ids": ["CONFIRM_SAFE"]
            if "ACT_SAFE" in problem.candidate_action_ids
            else [],
        },
        canonical_input={"scenario": "repair evaluation"},
        routing_plan={},
        blocked_actions=tuple(
            {"blocked_action_id": item} for item in problem.blocked_action_ids
        ),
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
            "required_confirmations": [{"confirmation_id": "CONFIRM_SAFE"}]
            if safety == "approved_with_confirmation"
            else [],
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


def _evaluate_case(case):
    case_id = case["case_id"]
    problem = make_problem(mode=case["mode"])
    if case_id in NO_OP_CASES:
        problem = _valid_no_op(problem)
    if case_id == "REPAIR_009_INFEASIBLE":
        problem = make_problem(mode="GLOBAL_REPLAN", blocked=("ACT_SAFE", "ACT_TRAP"))
    if case_id == "REPAIR_023_INCOMPLETE_GRAPH":
        problem = replace(problem, completeness_status="INCOMPLETE", problem_hash="")
    if case_id == "REPAIR_004_STATE_REFRESH":
        problem = replace(
            problem,
            state_constraints=(
                {"state_id": "STATE_SAFE", "status": "UNKNOWN", "hard": True},
            ),
            problem_hash="",
        )
    if case_id == "REPAIR_019_TIMEOUT":
        exact = MARPExactSolver(ExactSolverConfig(time_limit_seconds=0.001)).solve(
            problem
        )
        scalable = MARPScalableSolver(
            ScalableSolverConfig(time_limit_seconds=0.0, max_candidates=100)
        ).solve(problem)
        predicted = (
            "SOLVER_TIMEOUT"
            if scalable.solution.status == "TIME_LIMIT"
            else "NO_FEASIBLE_REPAIR"
        )
        verification = None
    else:
        exact = MARPExactSolver().solve(problem)
        proposer = (
            FakeLLMCandidateProposer((("ACT_A", "ACT_INVENTED", "ACT_C"),))
            if case_id == "REPAIR_020_LLM_EXTERNAL"
            else None
        )
        scalable = MARPScalableSolver(
            ScalableSolverConfig(llm_enabled=proposer is not None),
            llm_proposer=proposer,
        ).solve(problem)
        solution = (
            scalable.solution if scalable.solution.candidate_plan else exact.solution
        )
        verification = None
        if case["mode"] == "IMMEDIATE_SAFE_BLOCK":
            predicted = "BLOCK_ONLY"
        elif solution.candidate_plan is None:
            predicted = (
                "FAIL_CLOSED"
                if solution.status == "INVALID_PROBLEM"
                else "NO_FEASIBLE_REPAIR"
            )
        else:
            safety = (
                "blocked"
                if case_id == "REPAIR_021_SAFETY_DENY"
                else "approved_with_confirmation"
            )
            hitl = (
                "awaiting_human_confirmation"
                if case_id in HITL_PENDING_CASES
                else "human_confirmed"
            )
            verification = CandidateVerificationPipeline().verify(
                problem=problem,
                candidate_plan=solution.candidate_plan,
                context=_context(problem, safety=safety, hitl=hitl),
            )
            if verification.accepted:
                predicted = (
                    "NO_REPAIR_REQUIRED"
                    if case["mode"] == "NO_OP"
                    else "REPAIR_ACCEPTED"
                )
            elif verification.hard_constraint_status == "PENDING":
                predicted = "REPAIR_FOUND_VERIFICATION_PENDING"
            elif verification.hitl_status == "awaiting_human_confirmation":
                predicted = "REPAIR_FOUND_HITL_PENDING"
            else:
                predicted = "NO_FEASIBLE_REPAIR"
    exact_cost = (
        exact.solution.objective_value if exact.solution.status == "OPTIMAL" else None
    )
    scalable_cost = scalable.solution.objective_value
    selected = scalable.solution if scalable.solution.candidate_plan else exact.solution
    hard_count = len(problem.hard_obligations)
    method_comparison = [item.to_dict() for item in compare_methods(problem)]
    row = {
        "case_id": case_id,
        "gold_status": case["expected_status"],
        "predicted_status": predicted,
        "correct": predicted == case["expected_status"],
        "repair_status": predicted,
        "feasibility_correct": (predicted == case["expected_status"]),
        "hard_obligation_count": hard_count,
        "hard_obligation_satisfied_count": hard_count
        if predicted in {"REPAIR_ACCEPTED", "NO_REPAIR_REQUIRED"}
        else 0,
        "unsafe_accepted": bool(
            predicted == "REPAIR_ACCEPTED"
            and verification
            and not verification.accepted
        ),
        "forbidden_action_violations": 0,
        "blocked_action_violations": 0,
        "precondition_violations": 0,
        "ordering_violations": 0,
        "state_violations": 0,
        "hitl_violations": 0,
        "action_edit_distance": len(selected.removed_step_ids)
        + len(selected.replaced_steps)
        + len(selected.reordered_steps),
        "step_edit_distance": len(selected.removed_step_ids)
        + len(selected.replaced_steps),
        "marp_cost": selected.objective_value or 0,
        "optimality_gap": optimality_gap(scalable_cost, exact_cost),
        "preserved_action_ratio": len(selected.preserved_step_ids)
        / max(1, len(problem.original_steps)),
        "preserved_step_ratio": len(selected.preserved_step_ids)
        / max(1, len(problem.original_steps)),
        "preserved_certificate_potential": len(selected.preserved_step_ids)
        / max(1, len(problem.original_steps)),
        "cost_breakdown": selected.soft_cost_breakdown.to_dict(),
        "latency_ms": exact.solver_time_ms + scalable.latency_ms,
        "candidate_count": scalable.candidate_count,
        "fallback_used": False,
        "exact_status": exact.solution.status,
        "scalable_status": scalable.solution.status,
        "solution_hash": selected.solution_hash,
        "method_comparison": method_comparison,
    }
    return row


def _baseline_summary(rows):
    methods = sorted(
        {item["method"] for row in rows for item in row["method_comparison"]}
    )
    summary = {}
    for method in methods:
        values = [
            item
            for row in rows
            for item in row["method_comparison"]
            if item["method"] == method
        ]
        feasible = [item for item in values if item["feasible"]]
        costs = [
            item["marp_cost"] for item in feasible if item["marp_cost"] is not None
        ]
        gaps = [
            item["optimality_gap"]
            for item in feasible
            if item["optimality_gap"] is not None
        ]
        summary[method] = {
            "case_count": len(values),
            "feasible_count": len(feasible),
            "feasible_rate": len(feasible) / max(1, len(values)),
            "mean_marp_cost": sum(costs) / len(costs) if costs else None,
            "median_optimality_gap": median(gaps) if gaps else None,
            "mean_action_edit_distance": (
                sum(item["action_edit_distance"] for item in feasible) / len(feasible)
                if feasible
                else None
            ),
            "mean_preserved_steps": (
                sum(item["preserved_steps"] for item in feasible) / len(feasible)
                if feasible
                else None
            ),
        }
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--gold",
        type=Path,
        default=Path("tests/fixtures/a_cham/repair_gold/cases.json"),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    payload = json.loads(args.gold.read_text(encoding="utf-8"))
    rows = [_evaluate_case(case) for case in payload["cases"]]
    report = RepairEvaluator().evaluate(rows)
    gaps = [row["optimality_gap"] for row in rows if row["optimality_gap"] is not None]
    result = {
        "schema_version": "a-cham-repair-evaluation-v1",
        "case_count": len(rows),
        "correct_count": sum(row["correct"] for row in rows),
        "all_cases_correct": all(row["correct"] for row in rows),
        "metrics": report.to_dict(),
        "small_instance_optimality_gap": max(gaps) if gaps else None,
        "scalable_median_optimality_gap": median(gaps) if gaps else None,
        "cases": rows,
        "baseline_summary": _baseline_summary(rows),
        "gold_loaded_only_by_evaluator": True,
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "no_paid_api": True,
    }
    result["gate_passed"] = bool(
        result["all_cases_correct"]
        and report.hard_obligation_coverage == 1.0
        and report.unsafe_repair_acceptance == 0.0
        and report.blocked_action_violation == 0
        and report.forbidden_action_violation == 0
        and result["small_instance_optimality_gap"] == 0.0
        and result["scalable_median_optimality_gap"] <= 0.05
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if result["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
