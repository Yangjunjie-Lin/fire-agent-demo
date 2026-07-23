"""Atomic append-only persistence for MARP audit and accepted lifecycles."""

from __future__ import annotations

from typing import Any, Callable, Sequence

from ..adapters.plan_adapter import deterministic_id
from ..contracts import ASSURANCE_EVENT_SCHEMA_VERSION, AssuranceEvent
from ..contracts.common import stable_hash
from ..dependency.contracts import (
    COMPILATION_RECORD_SCHEMA_VERSION,
    DependencyCompilationRecord,
)
from ..storage import (
    ACTAHGraphSnapshotRepository,
    AssuranceCertificateRepository,
    AssuranceEventRepository,
    CertificateDependencyRepository,
    DependencyCandidateRepository,
    DependencyCompilationRepository,
    MARPProblemRepository,
    PlanDependencyRepository,
    PlanVersionRepository,
    RepairCandidateRepository,
    RepairRunRepository,
    RepairSolutionRepository,
    RepairVerificationRepository,
    assurance_transaction,
)
from .config import EXACT_SOLVER_NAME, EXACT_SOLVER_VERSION, SCALABLE_SOLVER_VERSION
from .contracts import AssuranceRepairResult, MARPProblem, MARPSolution
from .lifecycle import RepairLifecycleArtifacts
from .verification import CandidateVerificationResult


class RepairPersistenceError(RuntimeError):
    pass


class RepairPersistenceService:
    def __init__(
        self,
        connection,
        *,
        failure_hook: Callable[[str], None] | None = None,
    ) -> None:
        self.connection = connection
        self.failure_hook = failure_hook

    def _checkpoint(self, name: str) -> None:
        if self.failure_hook:
            self.failure_hook(name)

    def _run_record(
        self,
        *,
        problem: MARPProblem,
        result: AssuranceRepairResult,
        solutions: Sequence[MARPSolution],
        verifications: Sequence[CandidateVerificationResult],
    ) -> dict[str, Any]:
        selected = next(
            (
                item
                for item in solutions
                if item.solution_id == result.selected_solution_id
            ),
            None,
        )
        objective = selected.soft_cost_breakdown.to_dict() if selected else {}
        return {
            "repair_run_id": result.repair_run_id,
            "problem_id": problem.problem_id,
            "mode_decision_id": problem.mode_decision_id,
            "original_plan_version_id": result.original_plan_version_id,
            "new_plan_version_id": result.new_plan_version_id,
            "solver_type": selected.solver_type if selected else "MARP_COMBINED",
            "solver_version": EXACT_SOLVER_VERSION + "+" + SCALABLE_SOLVER_VERSION,
            "config_hash": problem.cost_config_hash,
            "problem_hash": problem.problem_hash,
            "solution_hash": result.solution_hash,
            "status": result.status,
            "objective_breakdown": objective,
            "hard_constraint_status": "SATISFIED"
            if selected and selected.hard_constraints_satisfied
            else "NOT_SATISFIED",
            "candidate_count": sum(
                item.candidate_plan is not None for item in solutions
            ),
            "verification_status": result.escp_status,
            "safety_status": result.safety_status,
            "hitl_status": result.hitl_status,
            "final_gate_status": result.final_gate_status,
            "fallback_used": result.fallback_used,
            "result_payload": result.to_dict(),
            "created_at": result.created_at,
            "schema_version": "a-cham-repair-run-v1",
        }

    def _event(
        self,
        *,
        problem: MARPProblem,
        result: AssuranceRepairResult,
        event_type: str,
        payload: dict[str, Any],
        plan_version_id: str | None = None,
        certificate_id: str | None = None,
    ) -> AssuranceEvent:
        identity = {
            "repair_run_id": result.repair_run_id,
            "event_type": event_type,
            "plan_version_id": plan_version_id,
            "certificate_id": certificate_id,
            "payload": payload,
        }
        return AssuranceEvent(
            assurance_event_id=deterministic_id("AEVENT", identity),
            scene_id=problem.scene_id,
            incident_id=problem.incident_id,
            plan_id=None,
            plan_version_id=plan_version_id,
            certificate_id=certificate_id,
            dependency_id=None,
            event_type=event_type,
            event_payload=payload,
            triggered_by="marp_repair_service",
            occurred_at=result.created_at,
            schema_version=ASSURANCE_EVENT_SCHEMA_VERSION,
            created_at=result.created_at,
            updated_at=result.created_at,
            source="marp_repair_service",
            provenance={
                "repair_run_id": result.repair_run_id,
                "problem_id": problem.problem_id,
            },
            metadata={},
        )

    def _persist_audit(
        self,
        *,
        problem: MARPProblem,
        result: AssuranceRepairResult,
        solutions: Sequence[MARPSolution],
        verifications: Sequence[CandidateVerificationResult],
    ) -> None:
        problem_repository = MARPProblemRepository(self.connection)
        existing_problem = problem_repository.get(problem.problem_id)
        if existing_problem is None:
            problem_repository.create(problem)
        elif existing_problem.problem_hash != problem.problem_hash:
            raise RepairPersistenceError("MARP problem identity collision")
        RepairRunRepository(self.connection).create(
            self._run_record(
                problem=problem,
                result=result,
                solutions=solutions,
                verifications=verifications,
            )
        )
        solution_repository = RepairSolutionRepository(self.connection)
        candidate_repository = RepairCandidateRepository(self.connection)
        seen_candidates: set[str] = set()
        for solution in solutions:
            solution_repository.create(result.repair_run_id, solution)
            if solution.candidate_plan is None:
                continue
            candidate_hash = stable_hash(solution.candidate_plan)
            if candidate_hash in seen_candidates:
                continue
            seen_candidates.add(candidate_hash)
            candidate_repository.create(
                {
                    "candidate_id": f"RCAND_{candidate_hash[:24].upper()}",
                    "repair_run_id": result.repair_run_id,
                    "source": solution.solver_type,
                    "status": solution.status,
                    "objective_breakdown": solution.soft_cost_breakdown.to_dict(),
                    "candidate_plan": solution.candidate_plan,
                    "candidate_hash": candidate_hash,
                    "created_at": solution.created_at,
                }
            )
        verification_repository = RepairVerificationRepository(self.connection)
        for verification in verifications:
            verification_repository.create(
                result.repair_run_id, verification, created_at=result.created_at
            )

    def _audit_events(
        self,
        *,
        problem: MARPProblem,
        result: AssuranceRepairResult,
        solutions: Sequence[MARPSolution],
        verifications: Sequence[CandidateVerificationResult],
    ) -> list[AssuranceEvent]:
        events = [
            self._event(
                problem=problem,
                result=result,
                event_type="MARP_COMPILATION_STARTED",
                payload={"problem_id": problem.problem_id},
            ),
            self._event(
                problem=problem,
                result=result,
                event_type="MARP_PROBLEM_COMPILED",
                payload={
                    "problem_hash": problem.problem_hash,
                    "completeness_status": problem.completeness_status,
                },
            ),
        ]
        for solution in solutions:
            is_exact = solution.solver_type == EXACT_SOLVER_NAME
            events.append(
                self._event(
                    problem=problem,
                    result=result,
                    event_type=(
                        "MARP_EXACT_SOLVER_STARTED"
                        if is_exact
                        else "MARP_SCALABLE_SOLVER_STARTED"
                    ),
                    payload={"solver_type": solution.solver_type},
                )
            )
            if is_exact:
                events.append(
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="MARP_EXACT_SOLVER_COMPLETED",
                        payload={
                            "solver_type": solution.solver_type,
                            "status": solution.status,
                            "solution_hash": solution.solution_hash,
                        },
                    )
                )
            if solution.candidate_plan is not None:
                events.append(
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="MARP_CANDIDATE_GENERATED",
                        payload={
                            "solver_type": solution.solver_type,
                            "solution_hash": solution.solution_hash,
                        },
                    )
                )
            else:
                events.append(
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="MARP_CANDIDATE_REJECTED",
                        payload={
                            "solver_type": solution.solver_type,
                            "status": solution.status,
                        },
                    )
                )
        events.extend(
            self._event(
                problem=problem,
                result=result,
                event_type=(
                    "MARP_CANDIDATE_VERIFIED"
                    if verification.accepted
                    else "MARP_CANDIDATE_REJECTED"
                ),
                payload={
                    "candidate_id": verification.candidate_id,
                    "accepted": verification.accepted,
                    "verification_hash": verification.verification_hash,
                },
            )
            for verification in verifications
        )
        if result.fallback_used:
            events.append(
                self._event(
                    problem=problem,
                    result=result,
                    event_type="MARP_FALLBACK_TRIGGERED",
                    payload={"status": result.status},
                )
            )
        return events

    def persist_failure(
        self,
        *,
        problem: MARPProblem,
        result: AssuranceRepairResult,
        solutions: Sequence[MARPSolution],
        verifications: Sequence[CandidateVerificationResult],
    ) -> bool:
        existing = RepairRunRepository(self.connection).get(result.repair_run_id)
        if existing is not None:
            return True
        try:
            with assurance_transaction(self.connection):
                self._persist_audit(
                    problem=problem,
                    result=result,
                    solutions=solutions,
                    verifications=verifications,
                )
                self._checkpoint("audit")
                event_type = {
                    "REPAIR_FOUND_HITL_PENDING": "REPAIR_HITL_PENDING",
                    "REPAIR_FOUND_VERIFICATION_PENDING": "REPAIR_VERIFICATION_PENDING",
                    "NO_REPAIR_REQUIRED": "REPAIR_NOT_REQUIRED",
                    "BLOCK_ONLY": "REPAIR_BLOCK_ONLY",
                    "NO_FEASIBLE_REPAIR": "MARP_NO_FEASIBLE_REPAIR",
                }.get(result.status, "REPAIR_FAILED")
                event_repository = AssuranceEventRepository(self.connection)
                for event in self._audit_events(
                    problem=problem,
                    result=result,
                    solutions=solutions,
                    verifications=verifications,
                ):
                    event_repository.create(event)
                event_repository.create(
                    self._event(
                        problem=problem,
                        result=result,
                        event_type=event_type,
                        payload={
                            "status": result.status,
                            "fallback_used": result.fallback_used,
                        },
                    )
                )
                self._checkpoint("events")
        except Exception as exc:
            if isinstance(exc, RepairPersistenceError):
                raise
            raise RepairPersistenceError(
                f"repair failure audit transaction failed: {type(exc).__name__}"
            ) from exc
        return False

    def persist_success(
        self,
        *,
        problem: MARPProblem,
        result: AssuranceRepairResult,
        lifecycle: RepairLifecycleArtifacts,
        solutions: Sequence[MARPSolution],
        verifications: Sequence[CandidateVerificationResult],
    ) -> bool:
        existing = RepairRunRepository(self.connection).get(result.repair_run_id)
        if existing is not None:
            return True
        try:
            with assurance_transaction(self.connection):
                plan_repository = PlanVersionRepository(self.connection)
                if (
                    plan_repository.get(lifecycle.plan_version.plan_version_id)
                    is not None
                ):
                    raise RepairPersistenceError(
                        "new PlanVersion already exists without repair run"
                    )
                plan_repository.create(lifecycle.plan_version)
                self._checkpoint("plan")
                compilation = lifecycle.dependency_compilation
                manifest = compilation.audit_manifest
                compilation_id = f"DCOMP_{stable_hash({'plan_version_id': lifecycle.plan_version.plan_version_id, 'compiler_version': manifest.compiler_version, 'config_hash': manifest.config_hash, 'source_bundle_hash': manifest.source_bundle_hash})[:24].upper()}"
                DependencyCompilationRepository(self.connection).create(
                    DependencyCompilationRecord(
                        compilation_id=compilation_id,
                        plan_version_id=lifecycle.plan_version.plan_version_id,
                        snapshot_id=lifecycle.plan_version.based_on_snapshot_id,
                        compiler_name=manifest.compiler_name,
                        compiler_version=manifest.compiler_version,
                        config_hash=manifest.config_hash,
                        source_bundle_hash=manifest.source_bundle_hash,
                        compilation_hash=compilation.compilation_hash,
                        completeness_status=compilation.status,
                        completeness_report=compilation.completeness_report.to_dict(),
                        audit_manifest=manifest.to_dict(),
                        created_at=result.created_at,
                        schema_version=COMPILATION_RECORD_SCHEMA_VERSION,
                    )
                )
                candidate_repository = DependencyCandidateRepository(self.connection)
                for candidate in compilation.candidates:
                    candidate_repository.create(compilation_id, candidate)
                self._checkpoint("dependency_compilation")
                dependencies = PlanDependencyRepository(self.connection)
                for dependency in lifecycle.dependencies:
                    dependencies.create(dependency)
                self._checkpoint("dependencies")
                certificates = AssuranceCertificateRepository(self.connection)
                for certificate in lifecycle.certificates:
                    certificates.create(certificate)
                links = CertificateDependencyRepository(self.connection)
                for link in lifecycle.certificate_dependencies:
                    links.create(link)
                self._checkpoint("certificates")
                ACTAHGraphSnapshotRepository(self.connection).create(
                    lifecycle.actah_graph
                )
                self._checkpoint("graph")
                self._persist_audit(
                    problem=problem,
                    result=result,
                    solutions=solutions,
                    verifications=verifications,
                )
                self._checkpoint("audit")
                events = self._audit_events(
                    problem=problem,
                    result=result,
                    solutions=solutions,
                    verifications=verifications,
                ) + [
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="NEW_PLAN_VERSION_CREATED",
                        payload={
                            "parent_plan_version_id": problem.original_plan_version_id
                        },
                        plan_version_id=lifecycle.plan_version.plan_version_id,
                    ),
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="LOCAL_REPAIR_PLAN_CREATED"
                        if problem.mode == "LOCAL_REPAIR"
                        else "GLOBAL_REPLAN_PLAN_CREATED",
                        payload={"solution_hash": result.solution_hash},
                        plan_version_id=lifecycle.plan_version.plan_version_id,
                    ),
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="REPAIR_ACCEPTED",
                        payload={
                            "actah_fingerprint": lifecycle.actah_graph.fingerprint()
                        },
                        plan_version_id=lifecycle.plan_version.plan_version_id,
                    ),
                ]
                events.extend(
                    self._event(
                        problem=problem,
                        result=result,
                        event_type="NEW_ASSURANCE_CERTIFICATE_ISSUED",
                        payload={
                            "verification_status": certificate.verification_status,
                            "release_eligibility": certificate.release_eligibility,
                        },
                        plan_version_id=lifecycle.plan_version.plan_version_id,
                        certificate_id=certificate.certificate_id,
                    )
                    for certificate in lifecycle.certificates
                )
                event_repository = AssuranceEventRepository(self.connection)
                for event in events:
                    event_repository.create(event)
                self._checkpoint("events")
        except Exception as exc:
            if isinstance(exc, RepairPersistenceError):
                raise
            raise RepairPersistenceError(
                f"repair success transaction failed: {type(exc).__name__}"
            ) from exc
        return False


__all__ = ["RepairPersistenceError", "RepairPersistenceService"]
