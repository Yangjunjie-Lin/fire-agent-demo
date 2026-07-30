"""Verified repair PlanVersion, dependency, ACTAH and certificate lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from ..adapters.certificate_adapter import compile_initial_assurance_certificates
from ..adapters.dependency_adapter import compile_explicit_plan_dependencies
from ..adapters.plan_adapter import compile_plan_version
from ..adapters.runtime_input import normalize_runtime_result
from ..contracts import (
    AssuranceCertificate,
    CertificateDependency,
    PlanDependency,
    PlanVersion,
    StateSnapshot,
)
from ..contracts.common import stable_record_hash, utc_iso
from ..contracts.plan import plan_hash_projection
from ..dependency import DependencyCompiler
from ..dependency.config import DependencyCompilerConfig
from ..dependency.source_bundle import build_dependency_source_bundle
from ..graph import ACTAHBuilder, ACTAHGraph
from .contracts import MARPProblem, MARPSolution
from .errors import RepairVerificationError
from .verification import CandidateVerificationResult


@dataclass(frozen=True, slots=True)
class RepairLifecycleArtifacts:
    plan_version: PlanVersion
    normalized_runtime_result: Any
    dependencies: tuple[PlanDependency, ...]
    certificates: tuple[AssuranceCertificate, ...]
    certificate_dependencies: tuple[CertificateDependency, ...]
    actah_graph: ACTAHGraph
    dependency_compilation: Any


def _lineage_certificate(
    certificate: AssuranceCertificate,
    *,
    old_certificates: Sequence[AssuranceCertificate],
    original_plan_version_id: str,
    trigger_event_id: str,
    repair_run_id: str,
) -> AssuranceCertificate:
    parent = next(
        (
            item.certificate_id
            for item in old_certificates
            if item.certificate_type == certificate.certificate_type
            and item.action_id == certificate.action_id
        ),
        None,
    )
    provenance = {
        **certificate.provenance,
        "supersedes_certificate_id": parent,
        "derived_from_plan_version_id": original_plan_version_id,
        "trigger_event_id": trigger_event_id,
        "repair_run_id": repair_run_id,
    }
    payload = {
        **certificate.to_dict(),
        "provenance": provenance,
        "certificate_hash": "",
    }
    payload["certificate_hash"] = stable_record_hash(
        payload,
        exclude=(
            "certificate_hash",
            "verification_status",
            "release_eligibility",
            "created_at",
            "updated_at",
            "revoked_at",
            "revocation_reason",
        ),
    )
    return AssuranceCertificate(**payload)


def compile_repair_lifecycle(
    *,
    problem: MARPProblem,
    solution: MARPSolution,
    verification: CandidateVerificationResult,
    original_plan: PlanVersion,
    state_snapshot: StateSnapshot | None,
    old_certificates: Sequence[AssuranceCertificate] = (),
    clock: Callable[[], Any] = lambda: "2026-01-02T03:04:05+00:00",
    repair_run_id: str,
) -> RepairLifecycleArtifacts:
    """Compile in memory only after every existing authority has accepted."""

    if not verification.accepted or not verification.release_eligibility:
        raise RepairVerificationError("unverified candidate cannot create PlanVersion")
    if solution.candidate_plan is None or not solution.hard_constraints_satisfied:
        raise RepairVerificationError(
            "structurally invalid solution cannot create PlanVersion"
        )
    now = utc_iso(clock())
    state_payload = state_snapshot.to_dict() if state_snapshot is not None else None
    normalized = normalize_runtime_result(
        verification.runtime_result,
        state_input=state_payload,
        clock=lambda: now,
        source="marp_verified_repair_normalizer",
    )
    if normalized.normalization_status not in {"COMPLETE", "PARTIAL"}:
        raise RepairVerificationError(
            "verified repair normalization is incomplete: "
            + ",".join(
                normalized.normalization_errors + normalized.normalization_warnings
            )
        )
    plan = compile_plan_version(
        normalized,
        parent_plan_version_id=original_plan.plan_version_id,
        planning_mode=problem.mode,
        version_number=original_plan.version_number + 1,
        clock=lambda: now,
    )
    plan_payload = plan.to_dict()
    plan_payload.update(
        {
            "trigger_event_ids": [problem.event_id],
            "candidate_source": solution.solver_type,
            "release_status": "NOT_ELIGIBLE",
            "provenance": {
                **plan.provenance,
                "repair_run_id": repair_run_id,
                "problem_id": problem.problem_id,
                "problem_hash": problem.problem_hash,
                "solution_id": solution.solution_id,
                "solution_hash": solution.solution_hash,
                "cost_breakdown": solution.soft_cost_breakdown.to_dict(),
                "preserved_step_ids": list(solution.preserved_step_ids),
                "changed_step_ids": list(solution.removed_step_ids),
            },
            "metadata": {
                **plan.metadata,
                "repair_scope": problem.repair_scope,
                "required_reverification_scope": solution.required_reverification_scope,
            },
            "plan_hash": "",
        }
    )
    plan_payload["plan_hash"] = stable_record_hash(plan_hash_projection(plan_payload))
    plan = PlanVersion(**plan_payload)
    explicit_dependencies, _ = compile_explicit_plan_dependencies(
        normalized,
        plan,
        clock=lambda: now,
    )
    source_bundle = build_dependency_source_bundle(
        normalized,
        state_snapshot=state_snapshot,
        runtime_result=verification.runtime_result,
        explicit_dependencies=explicit_dependencies,
    )
    compilation = DependencyCompiler(clock=lambda: now).compile(
        plan_version=plan,
        normalized_runtime_result=normalized,
        state_snapshot=state_snapshot,
        certificates=(),
        source_bundle=source_bundle,
        config=DependencyCompilerConfig(),
    )
    if not compilation.completeness_report.dependency_completeness_assumption_satisfied:
        raise RepairVerificationError("new dependency compilation is incomplete")
    certificates, links = compile_initial_assurance_certificates(
        normalized,
        plan,
        compilation.compiled_dependencies,
        compilation.legacy_compilation_report,
        clock=lambda: now,
    )
    certificates = [
        _lineage_certificate(
            item,
            old_certificates=old_certificates,
            original_plan_version_id=original_plan.plan_version_id,
            trigger_event_id=problem.event_id,
            repair_run_id=repair_run_id,
        )
        for item in certificates
    ]
    if not certificates or any(
        item.verification_status != "VERIFIED" for item in certificates
    ):
        raise RepairVerificationError(
            "new certificates are not fully verified: "
            + ";".join(
                f"{item.certificate_type}:{item.action_id or 'PLAN'}:{item.verification_status}:{','.join(item.failure_reasons)}"
                for item in certificates
                if item.verification_status != "VERIFIED"
            )
        )
    if not any(
        item.certificate_type == "PLAN" and item.release_eligibility == "ELIGIBLE"
        for item in certificates
    ):
        raise RepairVerificationError("new plan certificate is not release eligible")
    graph = ACTAHBuilder(clock=lambda: now).build(
        plan_version=plan,
        plan_dependencies=compilation.compiled_dependencies,
        certificates=certificates,
        certificate_dependencies=links,
        state_snapshot=state_snapshot,
        dependency_compilation_status=compilation.status,
        missing_dependency_categories=compilation.completeness_report.missing_dependency_categories,
        catalog_action_ids=list(problem.candidate_action_ids),
    )
    report = graph.validate(at_time=now)
    if report.errors:
        raise RepairVerificationError(
            "new ACTAH is invalid: " + ",".join(report.error_codes)
        )
    return RepairLifecycleArtifacts(
        plan_version=plan,
        normalized_runtime_result=normalized,
        dependencies=tuple(compilation.compiled_dependencies),
        certificates=tuple(certificates),
        certificate_dependencies=tuple(links),
        actah_graph=graph,
        dependency_compilation=compilation,
    )


__all__ = ["RepairLifecycleArtifacts", "compile_repair_lifecycle"]
