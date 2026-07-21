"""Offline MARP orchestration with fail-closed authority preservation."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter
from typing import Any, Callable, Sequence

from ..contracts import AssuranceCertificate, PlanVersion, StateSnapshot
from ..contracts.common import stable_hash, utc_iso
from .config import ExactSolverConfig, ScalableSolverConfig
from .contracts import AssuranceRepairResult, MARPProblem, MARPSolution
from .exact_solver import MARPExactSolver
from .lifecycle import RepairLifecycleArtifacts, compile_repair_lifecycle
from .scalable_solver import MARPScalableSolver
from .verification import (
    CandidateVerificationPipeline,
    CandidateVerificationResult,
    RepairVerificationContext,
)


@dataclass(frozen=True, slots=True)
class RepairExecution:
    result: AssuranceRepairResult
    lifecycle: RepairLifecycleArtifacts | None
    verifications: tuple[CandidateVerificationResult, ...]
    fallback_audit: dict[str, Any] | None


def _empty_result(
    *,
    problem: MARPProblem,
    repair_run_id: str,
    status: str,
    exact: MARPSolution | None,
    scalable: MARPSolution | None,
    verification: CandidateVerificationResult | None,
    latency_ms: float,
    fallback_used: bool = False,
) -> AssuranceRepairResult:
    return AssuranceRepairResult(
        repair_run_id=repair_run_id,
        problem_id=problem.problem_id,
        mode=problem.mode,
        original_plan_version_id=problem.original_plan_version_id,
        new_plan_version_id=None,
        exact_solution=exact,
        scalable_solution=scalable,
        selected_solution_id=None,
        status=status,
        escp_status=verification.escp_status if verification else "NOT_RUN",
        plan_verifier_status=verification.plan_verifier_status
        if verification
        else "NOT_RUN",
        safety_status=verification.safety_status if verification else "NOT_RUN",
        hitl_status=verification.hitl_status if verification else "NOT_RUN",
        final_gate_status=verification.final_gate_status if verification else "NOT_RUN",
        dependency_completeness="NOT_COMPILED",
        new_actah_fingerprint=None,
        new_certificate_ids=(),
        release_eligibility=False,
        fallback_used=fallback_used,
        solution_hash=stable_hash(
            {
                "problem_hash": problem.problem_hash,
                "status": status,
                "fallback_used": fallback_used,
            }
        ),
        latency_ms=latency_ms,
        created_at=utc_iso("2026-01-02T03:04:05+00:00"),
    )


class MARPRepairService:
    """Solvers propose; existing deterministic authorities accept or reject."""

    def __init__(
        self,
        *,
        exact_config: ExactSolverConfig | None = None,
        scalable_config: ScalableSolverConfig | None = None,
        verification_pipeline: CandidateVerificationPipeline | None = None,
        fallback_runner: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        persistence_service: Any = None,
    ) -> None:
        self.exact_solver = MARPExactSolver(exact_config)
        self.scalable_solver = MARPScalableSolver(scalable_config)
        self.verification_pipeline = (
            verification_pipeline or CandidateVerificationPipeline()
        )
        self.fallback_runner = fallback_runner
        self.persistence_service = persistence_service

    def repair(
        self,
        *,
        problem: MARPProblem,
        original_plan: PlanVersion,
        context: RepairVerificationContext,
        state_snapshot: StateSnapshot | None,
        old_certificates: Sequence[AssuranceCertificate] = (),
        graph: Any = None,
    ) -> RepairExecution:
        started = perf_counter()
        repair_run_id = f"RPAIR_{stable_hash({'problem_hash': problem.problem_hash, 'original_plan_version_id': original_plan.plan_version_id})[:24].upper()}"
        if original_plan.plan_version_id != problem.original_plan_version_id:
            result = _empty_result(
                problem=problem,
                repair_run_id=repair_run_id,
                status="INVALID_INPUT",
                exact=None,
                scalable=None,
                verification=None,
                latency_ms=(perf_counter() - started) * 1000,
            )
            return RepairExecution(result, None, (), None)
        exact = self.exact_solver.solve(problem).solution
        scalable = self.scalable_solver.solve(problem, graph=graph).solution
        if problem.mode == "IMMEDIATE_SAFE_BLOCK":
            result = _empty_result(
                problem=problem,
                repair_run_id=repair_run_id,
                status="BLOCK_ONLY",
                exact=exact,
                scalable=scalable,
                verification=None,
                latency_ms=(perf_counter() - started) * 1000,
            )
            if self.persistence_service:
                self.persistence_service.persist_failure(
                    problem=problem,
                    result=result,
                    solutions=(exact, scalable),
                    verifications=(),
                )
            return RepairExecution(result, None, (), None)
        candidates: list[MARPSolution] = []
        for item in (scalable, exact):
            if item.candidate_plan is None or not item.hard_constraints_satisfied:
                continue
            if all(
                existing.solution_hash != item.solution_hash for existing in candidates
            ):
                candidates.append(item)
        verifications: list[CandidateVerificationResult] = []
        selected_solution: MARPSolution | None = None
        selected_verification: CandidateVerificationResult | None = None
        for solution in candidates:
            verification = self.verification_pipeline.verify(
                problem=problem,
                candidate_plan=solution.candidate_plan or {},
                context=context,
            )
            verifications.append(verification)
            if verification.accepted:
                selected_solution = solution
                selected_verification = verification
                break
        if problem.mode == "NO_OP":
            verification = verifications[0] if verifications else None
            status = (
                "NO_REPAIR_REQUIRED"
                if verification and verification.accepted
                else "FAIL_CLOSED"
            )
            result = _empty_result(
                problem=problem,
                repair_run_id=repair_run_id,
                status=status,
                exact=exact,
                scalable=scalable,
                verification=verification,
                latency_ms=(perf_counter() - started) * 1000,
            )
            if self.persistence_service:
                self.persistence_service.persist_failure(
                    problem=problem,
                    result=result,
                    solutions=(exact, scalable),
                    verifications=tuple(verifications),
                )
            return RepairExecution(result, None, tuple(verifications), None)
        if selected_solution is None or selected_verification is None:
            pending = next(
                (
                    item
                    for item in verifications
                    if item.hitl_status == "awaiting_human_confirmation"
                ),
                None,
            )
            if pending is not None:
                status = "REPAIR_FOUND_HITL_PENDING"
            elif any(
                item.hard_constraint_status == "PENDING" for item in verifications
            ):
                status = "REPAIR_FOUND_VERIFICATION_PENDING"
            elif any(item.status == "TIME_LIMIT" for item in (exact, scalable)):
                status = "SOLVER_TIMEOUT"
            else:
                status = "NO_FEASIBLE_REPAIR"
            fallback_audit = None
            fallback_used = False
            if self.fallback_runner is not None:
                fallback_used = True
                try:
                    fallback_audit = self.fallback_runner(
                        {
                            "problem": problem.to_dict(),
                            "original_plan": original_plan.to_dict(),
                        }
                    )
                except Exception as exc:
                    fallback_audit = {"status": "failed", "error": type(exc).__name__}
            result = _empty_result(
                problem=problem,
                repair_run_id=repair_run_id,
                status=status,
                exact=exact,
                scalable=scalable,
                verification=pending or (verifications[-1] if verifications else None),
                latency_ms=(perf_counter() - started) * 1000,
                fallback_used=fallback_used,
            )
            if self.persistence_service:
                self.persistence_service.persist_failure(
                    problem=problem,
                    result=result,
                    solutions=(exact, scalable),
                    verifications=tuple(verifications),
                )
            return RepairExecution(result, None, tuple(verifications), fallback_audit)
        try:
            lifecycle = compile_repair_lifecycle(
                problem=problem,
                solution=selected_solution,
                verification=selected_verification,
                original_plan=original_plan,
                state_snapshot=state_snapshot,
                old_certificates=old_certificates,
                clock=context.clock,
                repair_run_id=repair_run_id,
            )
        except Exception as exc:
            result = _empty_result(
                problem=problem,
                repair_run_id=repair_run_id,
                status="FAIL_CLOSED",
                exact=exact,
                scalable=scalable,
                verification=selected_verification,
                latency_ms=(perf_counter() - started) * 1000,
            )
            if self.persistence_service:
                self.persistence_service.persist_failure(
                    problem=problem,
                    result=result,
                    solutions=(exact, scalable),
                    verifications=tuple(verifications),
                )
            return RepairExecution(
                result,
                None,
                tuple(verifications),
                {
                    "stage": "repair_lifecycle",
                    "status": "failed_closed",
                    "error": type(exc).__name__,
                    "message": str(exc),
                },
            )
        result = AssuranceRepairResult(
            repair_run_id=repair_run_id,
            problem_id=problem.problem_id,
            mode=problem.mode,
            original_plan_version_id=problem.original_plan_version_id,
            new_plan_version_id=lifecycle.plan_version.plan_version_id,
            exact_solution=exact,
            scalable_solution=scalable,
            selected_solution_id=selected_solution.solution_id,
            status="REPAIR_ACCEPTED",
            escp_status=selected_verification.escp_status,
            plan_verifier_status=selected_verification.plan_verifier_status,
            safety_status=selected_verification.safety_status,
            hitl_status=selected_verification.hitl_status,
            final_gate_status=selected_verification.final_gate_status,
            dependency_completeness=lifecycle.dependency_compilation.status,
            new_actah_fingerprint=lifecycle.actah_graph.fingerprint(),
            new_certificate_ids=tuple(
                item.certificate_id for item in lifecycle.certificates
            ),
            release_eligibility=True,
            fallback_used=False,
            solution_hash=selected_solution.solution_hash,
            latency_ms=(perf_counter() - started) * 1000,
            created_at=utc_iso(context.clock()),
        )
        if self.persistence_service:
            self.persistence_service.persist_success(
                problem=problem,
                result=result,
                lifecycle=lifecycle,
                solutions=(exact, scalable),
                verifications=tuple(verifications),
            )
        return RepairExecution(result, lifecycle, tuple(verifications), None)


__all__ = ["MARPRepairService", "RepairExecution"]
