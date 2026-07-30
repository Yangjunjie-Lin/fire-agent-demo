"""Affected-subgraph pruning and deterministic bounded beam MARP search."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any

from .candidate_generation import (
    DisabledLLMCandidateProposer,
    LLMCandidateProposer,
    LLMCandidateRequest,
    validate_llm_candidates,
)
from .config import SCALABLE_SOLVER_NAME, SCALABLE_SOLVER_VERSION, ScalableSolverConfig
from .constraints import MARPConstraintCompiler
from .contracts import MARPProblem, MARPSolution
from .exact_solver import _solution
from .objective import candidate_rank


@dataclass(frozen=True, slots=True)
class AffectedSubgraph:
    original_node_count: int
    original_edge_count: int
    mutable_node_ids: tuple[str, ...]
    boundary_constraints: tuple[dict[str, Any], ...]
    preserved_external_dependencies: tuple[str, ...]
    candidate_action_ids: tuple[str, ...]
    critical_obligation_ids: tuple[str, ...]
    complete: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_node_count": self.original_node_count,
            "original_edge_count": self.original_edge_count,
            "mutable_node_ids": list(self.mutable_node_ids),
            "boundary_constraints": list(self.boundary_constraints),
            "preserved_external_dependencies": list(
                self.preserved_external_dependencies
            ),
            "candidate_action_ids": list(self.candidate_action_ids),
            "critical_obligation_ids": list(self.critical_obligation_ids),
            "complete": self.complete,
        }


class AffectedSubgraphPruner:
    def prune(self, problem: MARPProblem, graph: Any = None) -> AffectedSubgraph:
        node_count = (
            len(getattr(graph, "nodes", ()))
            if graph is not None
            else len(problem.original_steps)
        )
        edge_count = (
            len(getattr(graph, "hyperedges", ()))
            if graph is not None
            else len(problem.ordering_constraints)
        )
        mutable = tuple(problem.mutable_step_ids)
        boundary = tuple(
            {"step_id": step_id, "kind": "immutable_boundary"}
            for step_id in problem.preserved_step_ids
        )
        external = tuple(
            sorted(
                {
                    str(value)
                    for item in problem.ordering_constraints
                    for value in item.get("depends_on", ())
                    if str(value)
                    not in {
                        str(step.get("action_id"))
                        for step in problem.original_steps
                        if str(step.get("step_id")) in mutable
                    }
                }
            )
        )
        obligations = tuple(
            sorted(
                str(item.get("obligation_id"))
                for item in problem.hard_obligations
                if item.get("obligation_id")
            )
        )
        complete = problem.completeness_status == "COMPLETE" and (
            problem.mode != "LOCAL_REPAIR" or bool(mutable)
        )
        return AffectedSubgraph(
            node_count,
            edge_count,
            mutable,
            boundary,
            external,
            problem.candidate_action_ids,
            obligations,
            complete,
        )


def filter_candidate_actions(problem: MARPProblem) -> tuple[str, ...]:
    prohibited = set(problem.forbidden_action_ids) | set(problem.blocked_action_ids)
    result = []
    for action in problem.candidate_actions:
        if action.action_id in prohibited or action.applicability == "DISALLOWED":
            continue
        if any(
            item.get("satisfied") is False
            or str(item.get("status") or "").upper() == "INVALID"
            for item in action.required_preconditions
        ):
            continue
        result.append(action.action_id)
    return tuple(sorted(result))


@dataclass(frozen=True, slots=True)
class ScalableSolverResult:
    solution: MARPSolution
    subgraph: AffectedSubgraph
    beam_expansions: int
    candidate_count: int
    verifier_calls: int
    latency_ms: float


class MARPScalableSolver:
    solver_name = SCALABLE_SOLVER_NAME
    solver_version = SCALABLE_SOLVER_VERSION

    def __init__(
        self,
        config: ScalableSolverConfig | None = None,
        *,
        llm_proposer: LLMCandidateProposer | None = None,
    ) -> None:
        self.config = config or ScalableSolverConfig()
        self.llm_proposer = llm_proposer or DisabledLLMCandidateProposer()

    def solve(self, problem: MARPProblem, *, graph: Any = None) -> ScalableSolverResult:
        started = perf_counter()
        subgraph = AffectedSubgraphPruner().prune(problem, graph)
        if problem.mode == "IMMEDIATE_SAFE_BLOCK":
            solution = _solution(
                problem=problem,
                status="BLOCK_ONLY",
                candidate_plan=None,
                solver_statistics={
                    "reason": "mode_immediate_safe_block",
                    "affected_subgraph_node_count": subgraph.original_node_count,
                    "affected_subgraph_edge_count": subgraph.original_edge_count,
                    "beam_width": self.config.beam_width,
                    "beam_expansions": 0,
                    "candidate_count": 0,
                    "verifier_calls": 0,
                    "solver_name": self.solver_name,
                    "solver_version": self.solver_version,
                    "config_hash": self.config.config_hash(),
                },
                hard=False,
                optimality_status="NOT_APPLICABLE",
                solver_type=self.solver_name,
            )
            return ScalableSolverResult(
                solution, subgraph, 0, 0, 0, (perf_counter() - started) * 1000
            )
        original = [str(item.get("action_id")) for item in problem.original_steps]
        if problem.mode == "NO_OP":
            plan = {
                "plan_id": problem.scene_id + "_NO_OP",
                "ordered_action_ids": original,
                "dependencies": list(problem.ordering_constraints),
            }
            check = MARPConstraintCompiler().check(problem, plan)
            solution = _solution(
                problem=problem,
                status="NO_REPAIR_REQUIRED"
                if check.hard_constraints_satisfied
                else "INVALID_PROBLEM",
                candidate_plan=plan if check.hard_constraints_satisfied else None,
                solver_statistics={"reason": "no_op"},
                hard=check.hard_constraints_satisfied,
                optimality_status="NOT_APPLICABLE",
                pending=check.to_dict(),
                solver_type=self.solver_name,
            )
            return ScalableSolverResult(
                solution, subgraph, 0, 1, 1, (perf_counter() - started) * 1000
            )
        if not subgraph.complete:
            solution = _solution(
                problem=problem,
                status="INVALID_PROBLEM",
                candidate_plan=None,
                solver_statistics={"reason": "incomplete_affected_subgraph"},
                hard=False,
                optimality_status="UNKNOWN",
                solver_type=self.solver_name,
            )
            return ScalableSolverResult(
                solution, subgraph, 0, 0, 0, (perf_counter() - started) * 1000
            )
        allowed = filter_candidate_actions(problem)
        if not allowed:
            solution = _solution(
                problem=problem,
                status="INFEASIBLE",
                candidate_plan=None,
                solver_statistics={"reason": "empty_candidate_space"},
                hard=False,
                optimality_status="HEURISTIC",
                solver_type=self.solver_name,
            )
            return ScalableSolverResult(
                solution, subgraph, 0, 0, 0, (perf_counter() - started) * 1000
            )
        mutable_positions = [
            index
            for index, step in enumerate(problem.original_steps)
            if str(step.get("step_id")) in set(problem.mutable_step_ids)
        ]
        beam: list[tuple[str, ...]] = [tuple(original)]
        seen = set(beam)
        candidates: list[tuple[str, ...]] = []
        expansions = 0
        verifier_calls = 0
        timed_out = False
        for _depth in range(min(self.config.max_depth, max(1, len(mutable_positions)))):
            next_beam: list[tuple[str, ...]] = []
            for state in beam:
                for position in mutable_positions:
                    if position >= len(state):
                        continue
                    for action_id in allowed:
                        if action_id in state and action_id != state[position]:
                            continue
                        changed = list(state)
                        changed[position] = action_id
                        candidate = tuple(changed)
                        expansions += 1
                        if candidate in seen:
                            continue
                        seen.add(candidate)
                        plan = {
                            "plan_id": problem.scene_id + "_BEAM",
                            "ordered_action_ids": list(candidate),
                            "dependencies": [
                                {
                                    "action_id": item.action_id,
                                    "depends_on": list(item.dependencies),
                                }
                                for item in problem.candidate_actions
                                if item.action_id in candidate
                            ],
                        }
                        verifier_calls += 1
                        check = MARPConstraintCompiler().check(problem, plan)
                        if check.hard_constraints_satisfied:
                            next_beam.append(candidate)
                            candidates.append(candidate)
                        if (
                            expansions >= self.config.max_candidates
                            or perf_counter() - started
                            >= self.config.time_limit_seconds
                        ):
                            timed_out = True
                            break
                    if timed_out:
                        break
                if timed_out:
                    break
            if timed_out or not next_beam:
                break
            next_beam.sort(
                key=lambda value: candidate_rank(
                    problem, {"ordered_action_ids": list(value), "dependencies": []}
                )
            )
            beam = next_beam[: self.config.beam_width]
        if self.config.llm_enabled:
            request = LLMCandidateRequest(
                allowed_action_ids=allowed,
                mutable_step_ids=problem.mutable_step_ids,
                hard_constraints=tuple(
                    item.to_dict()
                    for item in MARPConstraintCompiler().compile(problem).constraints
                ),
                current_state={"snapshot_id": problem.current_snapshot_id},
                affected_obligations=tuple(
                    str(item.get("obligation_id"))
                    for item in problem.hard_obligations
                    if item.get("obligation_id")
                ),
                max_candidates=self.config.max_candidates,
            )
            proposals = validate_llm_candidates(
                self.llm_proposer.propose(request),
                allowed_action_ids=allowed,
                max_candidates=self.config.max_candidates,
            )
            for candidate in proposals:
                if candidate in seen:
                    continue
                seen.add(candidate)
                plan = {
                    "plan_id": problem.scene_id + "_LLM_PROPOSAL",
                    "ordered_action_ids": list(candidate),
                    "dependencies": [],
                }
                verifier_calls += 1
                if (
                    MARPConstraintCompiler()
                    .check(problem, plan)
                    .hard_constraints_satisfied
                ):
                    candidates.append(candidate)
        if not candidates:
            mapped = "TIME_LIMIT" if timed_out else "INFEASIBLE"
            solution = _solution(
                problem=problem,
                status=mapped,
                candidate_plan=None,
                solver_statistics={
                    "beam_width": self.config.beam_width,
                    "beam_expansions": expansions,
                    "candidate_count": 0,
                    "verifier_calls": verifier_calls,
                    "timed_out": timed_out,
                },
                hard=False,
                optimality_status="HEURISTIC",
                solver_type=self.solver_name,
            )
            return ScalableSolverResult(
                solution,
                subgraph,
                expansions,
                0,
                verifier_calls,
                (perf_counter() - started) * 1000,
            )
        plan_candidates = [
            {
                "plan_id": problem.scene_id + "_BEAM",
                "ordered_action_ids": list(candidate),
                "dependencies": [
                    {"action_id": item.action_id, "depends_on": list(item.dependencies)}
                    for item in problem.candidate_actions
                    if item.action_id in candidate
                ],
            }
            for candidate in candidates
        ]
        plan_candidates.sort(key=lambda plan: candidate_rank(problem, plan))
        selected = plan_candidates[0]
        check = MARPConstraintCompiler().check(problem, selected)
        stats = {
            "beam_width": self.config.beam_width,
            "max_depth": self.config.max_depth,
            "beam_expansions": expansions,
            "candidate_count": len(plan_candidates),
            "verifier_calls": verifier_calls,
            "timed_out": timed_out,
            "solver_name": self.solver_name,
            "solver_version": self.solver_version,
            "llm_enabled": self.config.llm_enabled,
            "llm_source": self.llm_proposer.name
            if self.config.llm_enabled
            else "disabled",
        }
        solution = _solution(
            problem=problem,
            status="FEASIBLE" if not timed_out else "TIME_LIMIT",
            candidate_plan=selected,
            solver_statistics=stats,
            hard=check.hard_constraints_satisfied,
            optimality_status="HEURISTIC",
            pending=check.to_dict(),
            required_scope="ENTIRE_PLAN",
            solver_type=self.solver_name,
        )
        return ScalableSolverResult(
            solution,
            subgraph,
            expansions,
            len(plan_candidates),
            verifier_calls,
            (perf_counter() - started) * 1000,
        )


ScalableMARPSolver = MARPScalableSolver


__all__ = [
    "AffectedSubgraph",
    "AffectedSubgraphPruner",
    "MARPScalableSolver",
    "ScalableMARPSolver",
    "ScalableSolverResult",
    "filter_candidate_actions",
]
