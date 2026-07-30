"""Deterministic CP-SAT exact oracle for small MARP instances."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from ..contracts.common import stable_hash, utc_iso
from .config import EXACT_SOLVER_NAME, EXACT_SOLVER_VERSION, ExactSolverConfig
from .constraints import MARPConstraintCompiler
from .contracts import MARPCostBreakdown, MARPProblem, MARPSolution
from .objective import evaluate_plan_cost

try:  # The dependency is optional for importing the rest of the assurance store.
    from ortools.sat.python import cp_model
except ImportError:  # pragma: no cover - exercised in minimal environments.
    cp_model = None


@dataclass(frozen=True, slots=True)
class ExactSolverResult:
    solution: MARPSolution
    variables: int
    constraints: int
    solver_time_ms: float
    objective_bound: float | None
    optimality_gap: float | None


def _solution(
    *,
    problem: MARPProblem,
    status: str,
    candidate_plan: dict[str, Any] | None,
    solver_statistics: dict[str, Any],
    hard: bool,
    optimality_status: str,
    fallback_used: bool = False,
    required_scope: str = "NONE",
    pending: dict[str, Any] | None = None,
    solver_type: str = EXACT_SOLVER_NAME,
) -> MARPSolution:
    candidate_plan = candidate_plan or None
    breakdown = (
        evaluate_plan_cost(problem, candidate_plan)
        if candidate_plan is not None
        else MARPCostBreakdown(
            action_edit_cost=0,
            new_action_cost=0,
            evidence_cost=0,
            state_refresh_cost=0,
            hitl_cost=0,
            reverification_cost=0,
            certificate_loss_cost=0,
            residual_risk_cost=0,
            total_cost=0,
        )
    )
    original_ids = [str(item.get("action_id")) for item in problem.original_steps]
    selected_ids = [
        str(item) for item in (candidate_plan or {}).get("ordered_action_ids", ())
    ]
    preserved = (
        tuple(
            str(item.get("step_id"))
            for item in problem.original_steps
            if str(item.get("action_id")) in selected_ids
            and str(item.get("step_id")) in problem.preserved_step_ids
        )
        if candidate_plan is not None
        else ()
    )
    removed = (
        tuple(
            str(item.get("step_id"))
            for item in problem.original_steps
            if str(item.get("action_id")) not in selected_ids
        )
        if candidate_plan is not None
        else ()
    )
    replaced = tuple(
        {
            "step_id": str(problem.original_steps[index].get("step_id")),
            "from": original_ids[index],
            "to": selected_ids[index],
        }
        for index in range(min(len(original_ids), len(selected_ids)))
        if original_ids[index] != selected_ids[index]
    )
    added = tuple(
        {"action_id": item, "position": index}
        for index, item in enumerate(selected_ids)
        if item not in original_ids
    )
    reordered = tuple(
        {"action_id": item, "from": original_ids.index(item), "to": index}
        for index, item in enumerate(selected_ids)
        if item in original_ids and original_ids.index(item) != index
    )
    pending = pending or {}
    semantic = {
        "solution_id": f"SOL_{stable_hash({'problem_hash': problem.problem_hash, 'plan': candidate_plan, 'status': status, 'solver_type': solver_type})[:24].upper()}",
        "problem_id": problem.problem_id,
        "solver_type": solver_type,
        "status": status,
        "candidate_plan": candidate_plan,
        "preserved_step_ids": preserved,
        "removed_step_ids": removed,
        "replaced_steps": replaced,
        "added_steps": added,
        "reordered_steps": reordered,
        "required_evidence_acquisitions": tuple(pending.get("required_evidence", ())),
        "required_state_refreshes": tuple(pending.get("required_state_refreshes", ())),
        "required_hitl": tuple(pending.get("required_hitl", ())),
        "required_reverification_scope": required_scope,
        "hard_constraints_satisfied": hard,
        "soft_cost_breakdown": breakdown.to_dict(),
        "objective_value": breakdown.total_cost if candidate_plan is not None else None,
        "optimality_status": optimality_status,
        "solver_statistics": solver_statistics,
        "fallback_used": fallback_used,
        "created_at": utc_iso("2026-01-02T03:04:05+00:00"),
        "schema_version": "a-cham-marp-solution-v1",
    }
    semantic["solution_id"] = semantic["solution_id"]
    hash_payload = dict(semantic)
    statistics = dict(hash_payload.get("solver_statistics") or {})
    for field in ("wall_time_ms", "latency_ms", "elapsed_ms"):
        statistics.pop(field, None)
    hash_payload["solver_statistics"] = statistics
    solution_hash = stable_hash(hash_payload)
    semantic["soft_cost_breakdown"] = breakdown
    return MARPSolution(solution_hash=solution_hash, **semantic)


class MARPExactSolver:
    """Build and solve a finite integer model; never returns a safety verdict."""

    solver_name = EXACT_SOLVER_NAME
    solver_version = EXACT_SOLVER_VERSION

    def __init__(self, config: ExactSolverConfig | None = None):
        self.config = config or ExactSolverConfig()

    def solve(self, problem: MARPProblem) -> ExactSolverResult:
        started = perf_counter()
        if problem.completeness_status != "COMPLETE":
            solution = _solution(
                problem=problem,
                status="INVALID_PROBLEM",
                candidate_plan=None,
                solver_statistics={"reason": "dependency_or_graph_incomplete"},
                hard=False,
                optimality_status="UNKNOWN",
            )
            return ExactSolverResult(
                solution, 0, 0, (perf_counter() - started) * 1000, None, None
            )
        if problem.mode == "IMMEDIATE_SAFE_BLOCK":
            solution = _solution(
                problem=problem,
                status="BLOCK_ONLY",
                candidate_plan=None,
                solver_statistics={
                    "reason": "mode_immediate_safe_block",
                    "num_variables": 0,
                    "num_constraints": 0,
                    "random_seed": self.config.random_seed,
                    "num_workers": self.config.num_workers,
                    "time_limit_seconds": self.config.time_limit_seconds,
                    "solver_name": self.solver_name,
                    "solver_version": self.solver_version,
                    "config_hash": self.config.config_hash(),
                },
                hard=False,
                optimality_status="NOT_APPLICABLE",
            )
            return ExactSolverResult(
                solution, 0, 0, (perf_counter() - started) * 1000, None, None
            )
        if problem.mode == "NO_OP":
            plan = {
                "plan_id": problem.scene_id + "_NO_OP",
                "ordered_action_ids": [
                    str(item.get("action_id")) for item in problem.original_steps
                ],
                "dependencies": list(problem.ordering_constraints),
            }
            check = MARPConstraintCompiler().check(problem, plan)
            status = (
                "NO_REPAIR_REQUIRED"
                if check.hard_constraints_satisfied
                else "INVALID_PROBLEM"
            )
            solution = _solution(
                problem=problem,
                status=status,
                candidate_plan=plan if check.hard_constraints_satisfied else None,
                solver_statistics={"reason": "no_op"},
                hard=check.hard_constraints_satisfied,
                optimality_status="NOT_APPLICABLE",
                pending=check.to_dict(),
            )
            return ExactSolverResult(
                solution,
                0,
                len(check.checked_constraint_ids),
                (perf_counter() - started) * 1000,
                None,
                None,
            )
        if cp_model is None:
            solution = _solution(
                problem=problem,
                status="INVALID_PROBLEM",
                candidate_plan=None,
                solver_statistics={"error": "ortools_not_installed"},
                hard=False,
                optimality_status="UNKNOWN",
            )
            return ExactSolverResult(
                solution, 0, 0, (perf_counter() - started) * 1000, None, None
            )
        try:
            model = cp_model.CpModel()
            candidate_ids = list(problem.candidate_action_ids)
            candidate_by_id = {
                item.action_id: item for item in problem.candidate_actions
            }
            original_steps = list(problem.original_steps)
            original_actions = [str(item.get("action_id")) for item in original_steps]
            position_count = (
                len(original_steps)
                if problem.mode == "LOCAL_REPAIR"
                else len(original_steps) + max(0, self.config.max_positions_extra)
            )
            x: dict[tuple[str, int], Any] = {
                (action_id, position): model.NewBoolVar(f"x_{action_id}_{position}")
                for action_id in candidate_ids
                for position in range(position_count)
            }
            occupied = [
                model.NewBoolVar(f"occupied_{position}")
                for position in range(position_count)
            ]
            for position in range(position_count):
                model.Add(
                    sum(x[action_id, position] for action_id in candidate_ids)
                    == occupied[position]
                )
                if position:
                    model.Add(occupied[position] <= occupied[position - 1])
            for action_id in candidate_ids:
                model.Add(
                    sum(x[action_id, position] for position in range(position_count))
                    <= 1
                )
            preserved_by_position = {
                index: str(step.get("action_id"))
                for index, step in enumerate(original_steps)
                if str(step.get("step_id")) in problem.preserved_step_ids
            }
            for position, action_id in preserved_by_position.items():
                if action_id not in candidate_by_id:
                    model.Add(occupied[position] == 0)
                else:
                    model.Add(x[action_id, position] == 1)
            for action_id in problem.forbidden_action_ids + problem.blocked_action_ids:
                if action_id in candidate_by_id:
                    for position in range(position_count):
                        model.Add(x[action_id, position] == 0)
            for action in problem.candidate_actions:
                if action.applicability == "DISALLOWED":
                    for position in range(position_count):
                        model.Add(x[action.action_id, position] == 0)
                for condition in action.required_preconditions:
                    if (
                        condition.get("satisfied") is False
                        or str(condition.get("status") or "").upper() == "INVALID"
                    ):
                        for position in range(position_count):
                            model.Add(x[action.action_id, position] == 0)
            for mandatory in problem.mandatory_action_ids:
                if mandatory not in candidate_by_id:
                    model.AddBoolOr([])
                else:
                    model.Add(
                        sum(
                            x[mandatory, position] for position in range(position_count)
                        )
                        == 1
                    )
            for obligation in problem.hard_obligations:
                required = [
                    str(item) for item in obligation.get("required_action_ids", ())
                ]
                required = [item for item in required if item in candidate_by_id]
                if obligation.get("satisfied") is False and not required:
                    model.AddBoolOr([])
                if required:
                    presence = [
                        sum(
                            x[action_id, position] for position in range(position_count)
                        )
                        for action_id in required
                    ]
                    if str(obligation.get("operator") or "AND").upper() == "OR":
                        model.Add(sum(presence) >= 1)
                    else:
                        for item in presence:
                            model.Add(item == 1)
                for prohibited in obligation.get("forbidden_action_ids", ()):
                    prohibited = str(prohibited)
                    if prohibited in candidate_by_id:
                        model.Add(
                            sum(
                                x[prohibited, position]
                                for position in range(position_count)
                            )
                            == 0
                        )
            for item in problem.ordering_constraints:
                action_id = str(item.get("action_id") or "")
                if action_id not in candidate_by_id:
                    continue
                for dependency in (str(value) for value in item.get("depends_on", ())):
                    if dependency not in candidate_by_id:
                        model.AddBoolOr([])
                        continue
                    for position in range(position_count):
                        prior = sum(
                            x[dependency, prior_position]
                            for prior_position in range(position)
                        )
                        model.Add(x[action_id, position] <= prior)
            presence = {
                action_id: sum(
                    x[action_id, position] for position in range(position_count)
                )
                for action_id in candidate_ids
            }
            objective_terms: list[Any] = []
            scale = problem.cost_config.integer_scale
            changed = model.NewBoolVar("plan_changed")
            change_indicators: list[Any] = []
            action_by_step = {
                str(item.get("step_id")): str(item.get("action_id"))
                for item in original_steps
                if item.get("step_id") and item.get("action_id")
            }
            original_dependencies = {
                str(item.get("action_id")): tuple(
                    sorted(
                        action_by_step.get(str(value), str(value))
                        for value in (
                            *item.get("dependency_step_ids", ()),
                            *item.get("predecessor_step_ids", ()),
                        )
                    )
                )
                for item in original_steps
                if item.get("action_id")
            }
            for action_id in candidate_ids:
                action = candidate_by_id[action_id]
                static_cost = (
                    len(action.required_evidence)
                    * problem.cost_config.evidence_acquisition_cost
                    + len(action.required_state)
                    * problem.cost_config.state_refresh_cost
                    + len(action.required_confirmations) * problem.cost_config.hitl_cost
                    + int(
                        round(
                            action.estimated_residual_risk
                            * problem.cost_config.residual_risk_weight
                            * scale
                        )
                    )
                )
                if action_id not in original_actions:
                    static_cost += action.new_action_cost
                if action_id in original_actions and tuple(
                    sorted(action.dependencies)
                ) != original_dependencies.get(action_id, ()):
                    static_cost += problem.cost_config.predecessor_change_cost
                objective_terms.append(static_cost * presence[action_id])
                if action_id in original_actions:
                    original_position = original_actions.index(action_id)
                    objective_terms.append(
                        problem.cost_config.action_reorder_cost
                        * (presence[action_id] - x[action_id, original_position])
                    )
                    objective_terms.append(
                        problem.cost_config.certificate_loss_cost
                        * (1 - presence[action_id])
                    )
            for position in range(len(original_actions)):
                delete = model.NewBoolVar(f"delete_{position}")
                model.Add(delete + occupied[position] == 1)
                objective_terms.append(problem.cost_config.action_delete_cost * delete)
                original_action = original_actions[position]
                same = x.get((original_action, position))
                if same is None:
                    replacement = occupied[position]
                    difference = 1
                else:
                    replacement = model.NewBoolVar(f"replace_{position}")
                    model.Add(replacement == occupied[position] - same)
                    difference = 1 - same
                objective_terms.append(
                    problem.cost_config.action_replace_cost * replacement
                )
                model.Add(changed >= difference)
                change_indicators.append(difference)
            for position in range(len(original_actions), position_count):
                model.Add(changed >= occupied[position])
                change_indicators.append(occupied[position])
            model.Add(changed <= sum(change_indicators))
            reverification_scope = str(
                next(
                    (
                        item.get("scope")
                        for item in problem.soft_objectives
                        if str(item.get("type")) == "reverification_scope"
                    ),
                    "ENTIRE_PLAN",
                )
            )
            scope_factor = {
                "NONE": 0,
                "ACTION": max(1, position_count),
                "SEGMENT": max(1, len(problem.mutable_step_ids)),
                "ENTIRE_PLAN": max(1, len(original_steps)),
            }.get(reverification_scope, 1)
            objective_terms.append(
                scope_factor * problem.cost_config.reverification_cost * changed
            )
            total = model.NewIntVar(0, 10**12, "marp_total_cost")
            model.Add(total == sum(objective_terms))
            model.Minimize(total)
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = max(
                0.001, float(self.config.time_limit_seconds)
            )
            solver.parameters.random_seed = int(self.config.random_seed)
            solver.parameters.num_search_workers = int(self.config.num_workers)
            solver.parameters.log_search_progress = bool(
                self.config.log_search_progress
            )
            first_status = solver.Solve(model)
            status_name = solver.StatusName(first_status)
            if first_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                mapped = (
                    "TIME_LIMIT"
                    if first_status == cp_model.UNKNOWN
                    else "INFEASIBLE"
                    if first_status == cp_model.INFEASIBLE
                    else "UNKNOWN"
                )
                stats = {
                    "status": status_name,
                    "num_variables": len(model.Proto().variables),
                    "num_constraints": len(model.Proto().constraints),
                    "wall_time_ms": solver.WallTime() * 1000,
                    "branches": solver.NumBranches(),
                    "conflicts": solver.NumConflicts(),
                    "random_seed": self.config.random_seed,
                    "num_workers": self.config.num_workers,
                }
                solution = _solution(
                    problem=problem,
                    status=mapped,
                    candidate_plan=None,
                    solver_statistics=stats,
                    hard=False,
                    optimality_status=mapped,
                )
                return ExactSolverResult(
                    solution,
                    len(model.Proto().variables),
                    len(model.Proto().constraints),
                    (perf_counter() - started) * 1000,
                    None,
                    None,
                )
            primary_value = int(round(solver.Value(total)))
            primary_bound = float(solver.BestObjectiveBound())
            model.Add(total == primary_value)
            tie_terms = []
            for action_id in candidate_ids:
                old_bonus = 0 if action_id in original_actions else 1
                for position in range(position_count):
                    tie_terms.append(
                        (
                            old_bonus * 10**4
                            + position * 10
                            + candidate_ids.index(action_id)
                        )
                        * x[action_id, position]
                    )
            model.Minimize(sum(tie_terms))
            second_status = solver.Solve(model)
            if second_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                second_status = first_status
            ordered: list[str] = []
            for position in range(position_count):
                selected = next(
                    (
                        action_id
                        for action_id in candidate_ids
                        if solver.Value(x[action_id, position])
                    ),
                    None,
                )
                if selected:
                    ordered.append(selected)
            plan = {
                "plan_id": problem.scene_id + "_MARP",
                "ordered_action_ids": ordered,
                "dependencies": [
                    {"action_id": item.action_id, "depends_on": list(item.dependencies)}
                    for item in problem.candidate_actions
                    if item.action_id in ordered
                ],
            }
            check = MARPConstraintCompiler().check(problem, plan)
            stats = {
                "status": solver.StatusName(second_status),
                "num_variables": len(model.Proto().variables),
                "num_constraints": len(model.Proto().constraints),
                "wall_time_ms": solver.WallTime() * 1000,
                "branches": solver.NumBranches(),
                "conflicts": solver.NumConflicts(),
                "objective_value": primary_value,
                "best_bound": primary_bound,
                "random_seed": self.config.random_seed,
                "num_workers": self.config.num_workers,
                "solver_name": self.solver_name,
                "solver_version": self.solver_version,
                "config_hash": self.config.config_hash(),
            }
            mapped = (
                "OPTIMAL"
                if first_status == cp_model.OPTIMAL
                and second_status == cp_model.OPTIMAL
                else "FEASIBLE"
            )
            if (
                mapped == "FEASIBLE"
                and solver.WallTime() >= self.config.time_limit_seconds
            ):
                mapped = "TIME_LIMIT"
            if not check.hard_constraints_satisfied:
                solution = _solution(
                    problem=problem,
                    status="INFEASIBLE",
                    candidate_plan=None,
                    solver_statistics={
                        **stats,
                        "hard_constraint_violations": list(check.violations),
                    },
                    hard=False,
                    optimality_status="INFEASIBLE",
                )
                return ExactSolverResult(
                    solution,
                    len(model.Proto().variables),
                    len(model.Proto().constraints),
                    (perf_counter() - started) * 1000,
                    primary_bound,
                    None,
                )
            solution = _solution(
                problem=problem,
                status=mapped,
                candidate_plan=plan,
                solver_statistics=stats,
                hard=check.hard_constraints_satisfied,
                optimality_status=mapped,
                pending=check.to_dict(),
                required_scope="ENTIRE_PLAN" if ordered != original_actions else "NONE",
            )
            gap = None
            if first_status == cp_model.OPTIMAL:
                gap = 0.0
            elif solution.objective_value:
                gap = max(
                    0.0,
                    (solution.objective_value - primary_bound)
                    / solution.objective_value,
                )
            return ExactSolverResult(
                solution,
                len(model.Proto().variables),
                len(model.Proto().constraints),
                (perf_counter() - started) * 1000,
                primary_bound,
                gap,
            )
        except Exception as exc:
            stats = {"error": type(exc).__name__, "message": str(exc)}
            solution = _solution(
                problem=problem,
                status="INVALID_PROBLEM",
                candidate_plan=None,
                solver_statistics=stats,
                hard=False,
                optimality_status="UNKNOWN",
            )
            return ExactSolverResult(
                solution, 0, 0, (perf_counter() - started) * 1000, None, None
            )


ExactMARPSolver = MARPExactSolver


__all__ = ["ExactMARPSolver", "ExactSolverResult", "MARPExactSolver"]
