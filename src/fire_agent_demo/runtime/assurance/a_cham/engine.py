"""Unique deterministic ACTAH -> A-CHAM transition orchestrator."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..contracts import AssuranceCertificate, PlanVersion
from ..contracts.common import stable_hash, stable_record_hash
from ..contracts.plan import plan_hash_projection
from ..graph import ACTAHGraph
from ..invalidation import AssuranceChangeEvent, InvalidationPropagationEngine
from ..mode_selection import AssuranceModeAnalysisPipeline
from ..repair import MARPProblemCompiler, MARPRepairService
from ..reverification import AssuranceBundle, SelectiveReverificationService
from .certificate_authority import (
    CertificateAuthorityService,
    certificate_lifecycle_status,
)
from .contracts import (
    AChamRuntimeContext,
    AChamTransitionResult,
    RepairAcceptanceStatus,
    TransitionStatus,
    TransitionTraceEntry,
)
from .invariants import (
    assert_no_stale_plan_persistence,
    check_no_stale_plan_persistence,
)


class AChamEngine:
    """Coordinate canonical assurance services; never create authority verdicts."""

    engine_name = "a_cham_transition_engine"
    engine_version = "1.0.0"

    def transition(
        self,
        plan_version: PlanVersion,
        assurance_graph: ACTAHGraph,
        certificates: tuple[AssuranceCertificate, ...],
        event_delta: AssuranceChangeEvent,
        runtime_context: AChamRuntimeContext,
    ) -> AChamTransitionResult:
        trace: list[TransitionTraceEntry] = []
        invariant_checks: list[dict[str, Any]] = []
        invalidation = None
        mode_analysis = None
        repair_execution = None
        reverification = None
        graph_after = assurance_graph
        certificates_after = tuple(certificates)
        selected_mode = "IMMEDIATE_SAFE_BLOCK"
        failure_stage = "INPUT_VALIDATION"

        def record(stage: str, outcome: str, *reasons: str, **details: Any) -> None:
            trace.append(
                TransitionTraceEntry(
                    sequence=len(trace) + 1,
                    stage=stage,
                    outcome=outcome,
                    reason_codes=tuple(sorted(set(reasons))),
                    details=details,
                    observed_at=runtime_context.at_time,
                )
            )

        def invariant(checkpoint: str, release_requested: bool) -> bool:
            check = check_no_stale_plan_persistence(
                checkpoint,
                invalidation_result=invalidation,
                release_requested=release_requested,
            )
            assert_no_stale_plan_persistence(check)
            invariant_checks.append(check.to_dict())
            record(
                "NO_STALE_PLAN_INVARIANT",
                "PASSED" if check.satisfied else "FAILED",
                *check.reason_codes,
                checkpoint=checkpoint,
                release_eligible=check.release_eligible,
            )
            return check.release_eligible

        try:
            self._validate_inputs(
                plan_version=plan_version,
                graph=assurance_graph,
                certificates=certificates,
                event=event_delta,
                context=runtime_context,
            )
            record(
                "INPUT_VALIDATION",
                "PASSED",
                "CONTRACTS_VALID",
                graph_fingerprint=assurance_graph.fingerprint(),
            )
            release_before = self._release_eligible(certificates)
            invariant("EVENT_HANDLING", release_before)

            failure_stage = "SOUND_INVALIDATION"
            invalidation = InvalidationPropagationEngine().propagate(
                event=event_delta,
                graph=assurance_graph,
                plan_version=plan_version,
                dependencies=runtime_context.dependencies,
                certificates=certificates,
                certificate_dependencies=runtime_context.certificate_dependencies,
                completeness_report=runtime_context.completeness_report,
                at_time=runtime_context.at_time,
            )
            graph_after = invalidation.graph_after
            record(
                "SOUND_INVALIDATION",
                invalidation.status,
                *invalidation.reason_codes,
                direct_matches=len(
                    invalidation.direct_invalidation_result.matched_dependency_ids
                ),
                impact_closure=len(invalidation.visited_node_ids),
                propagation_hash=invalidation.propagation_hash,
            )

            failure_stage = "CERTIFICATE_REVOCATION"
            certificates_after = CertificateAuthorityService().apply_invalidation(
                certificates=certificates,
                dispositions=invalidation.certificate_dispositions,
                event_id=event_delta.event_id,
                propagation_run_id=invalidation.propagation_run_id,
                at_time=runtime_context.at_time,
            )
            release_after_invalidation = bool(
                release_before and invalidation.plan_release_eligibility_after
            )
            release_after_invalidation = invariant(
                "INVALIDATION", release_after_invalidation
            )
            record(
                "CERTIFICATE_REVOCATION",
                "COMPLETED",
                "IMMUTABLE_LIFECYCLE_APPLIED",
                revoked_certificate_ids=list(invalidation.revoked_certificate_ids),
                recheck_required_certificate_ids=list(
                    invalidation.recheck_required_certificate_ids
                ),
            )

            failure_stage = "MODE_SELECTION"
            mode_analysis = AssuranceModeAnalysisPipeline().analyze(
                propagation_result=invalidation,
                graph=graph_after,
                plan_version=plan_version,
                declared_alternatives=runtime_context.declared_alternatives,
                hard_invariant_context=runtime_context.hard_invariant_context,
                at_time=runtime_context.at_time,
            )
            selected_mode = mode_analysis.decision.selected_mode
            release_after_mode = invariant(
                "MODE_SELECTION", release_after_invalidation
            )
            record(
                "MODE_SELECTION",
                mode_analysis.decision.decision_status,
                *mode_analysis.decision.reason_codes,
                selected_mode=selected_mode,
                decision_hash=mode_analysis.decision.decision_hash,
            )

            if selected_mode == "NO_OP":
                release_no_op = bool(
                    release_after_mode
                    and not invalidation.affected_action_ids
                    and not invalidation.revoked_certificate_ids
                    and not invalidation.recheck_required_certificate_ids
                )
                for checkpoint in (
                    "PRE_REPAIR",
                    "POST_REPAIR",
                    "REVERIFICATION",
                    "PRE_FINAL_GATE",
                ):
                    release_no_op = invariant(checkpoint, release_no_op)
                record(
                    "NO_OP_RETENTION",
                    "CONFIRMED",
                    "CERTIFICATE_AND_CONTEXT_RETAINED",
                )
                return self._result(
                    status=TransitionStatus.COMPLETED,
                    selected_mode=selected_mode,
                    plan_before=plan_version,
                    plan_after=plan_version,
                    graph_before=assurance_graph,
                    graph_after=graph_after,
                    certificates_before=certificates,
                    certificates_after=certificates_after,
                    invalidation=invalidation,
                    mode_analysis=mode_analysis,
                    repair_execution=None,
                    reverification=None,
                    repair_status=None,
                    release_eligible=release_no_op,
                    pointer_updated=False,
                    invariant_checks=invariant_checks,
                    trace=trace,
                    at_time=runtime_context.at_time,
                )

            if selected_mode == "IMMEDIATE_SAFE_BLOCK":
                for checkpoint in (
                    "PRE_REPAIR",
                    "POST_REPAIR",
                    "REVERIFICATION",
                    "PRE_FINAL_GATE",
                ):
                    invariant(checkpoint, False)
                record(
                    "IMMEDIATE_SAFE_BLOCK",
                    "BLOCKED",
                    "RELEASE_WITHHELD",
                )
                return self._result(
                    status=TransitionStatus.SAFE_BLOCKED,
                    selected_mode=selected_mode,
                    plan_before=plan_version,
                    plan_after=None,
                    graph_before=assurance_graph,
                    graph_after=graph_after,
                    certificates_before=certificates,
                    certificates_after=certificates_after,
                    invalidation=invalidation,
                    mode_analysis=mode_analysis,
                    repair_execution=None,
                    reverification=None,
                    repair_status=None,
                    release_eligible=False,
                    pointer_updated=False,
                    invariant_checks=invariant_checks,
                    trace=trace,
                    at_time=runtime_context.at_time,
                )

            failure_stage = "MARP_REPAIR"
            invariant("PRE_REPAIR", False)
            if runtime_context.repair_verification_context is None:
                raise ValueError("repair_verification_context is required for MARP")
            problem = MARPProblemCompiler().compile(
                mode_decision=mode_analysis.decision,
                invalidation_result=invalidation,
                original_plan=plan_version,
                action_catalog=runtime_context.action_catalog,
                current_snapshot=runtime_context.state_snapshot,
                dependency_compilation_hash=runtime_context.dependency_compilation_hash,
                rules=runtime_context.rules,
                evidence=runtime_context.evidence,
                confirmations=runtime_context.confirmations,
                resources=runtime_context.resources,
                mandatory_action_ids=runtime_context.mandatory_action_ids,
                forbidden_action_ids=runtime_context.forbidden_action_ids,
                blocked_action_ids=runtime_context.blocked_action_ids,
                created_at=runtime_context.at_time,
            )
            repair_execution = MARPRepairService().repair(
                problem=problem,
                original_plan=plan_version,
                context=runtime_context.repair_verification_context,
                state_snapshot=runtime_context.state_snapshot,
                old_certificates=certificates_after,
                graph=graph_after,
            )
            repair_status = self._repair_acceptance_status(repair_execution)
            invariant("POST_REPAIR", False)
            record(
                "MARP_REPAIR",
                repair_execution.result.status,
                repair_status,
                problem_id=problem.problem_id,
                exact_status=repair_execution.result.exact_solution.status,
                scalable_status=repair_execution.result.scalable_solution.status,
            )
            if (
                repair_status is not RepairAcceptanceStatus.ACCEPTED
                or repair_execution.lifecycle is None
            ):
                raise ValueError(f"repair was not accepted: {repair_status.value}")

            failure_stage = "SELECTIVE_REVERIFICATION"
            if runtime_context.old_assurance_bundle is None:
                raise ValueError("old_assurance_bundle is required for re-verification")
            if runtime_context.reverification_authority is None:
                raise ValueError("reverification_authority is required")
            new_bundle = self._new_bundle(
                runtime_context=runtime_context,
                repair_execution=repair_execution,
            )
            reverification = SelectiveReverificationService(
                clock=lambda: runtime_context.at_time
            ).run(
                old_bundle=runtime_context.old_assurance_bundle,
                new_bundle=new_bundle,
                authority=runtime_context.reverification_authority,
                invalidation_result=invalidation,
                persist=False,
            )
            invariant("REVERIFICATION", False)
            record(
                "SELECTIVE_REVERIFICATION",
                reverification.result.incremental_verdict,
                *(reverification.equivalence.reason_codes or ("INCREMENTAL_FULL_EQUIVALENT",)),
                reused=len(reverification.result.reused_source_certificate_ids),
                reverified=len(reverification.result.reverified_action_ids),
                equivalent=reverification.equivalence.equivalent,
            )
            if not reverification.equivalence.equivalent:
                raise ValueError("incremental/full verification mismatch")
            if not reverification.result.release_eligibility:
                raise ValueError("Final Gate did not authorize release")
            derived = tuple(reverification.derived_certificates)
            if not derived:
                raise ValueError("accepted new PlanVersion has no derived certificates")
            CertificateAuthorityService.assert_lineage(
                old_certificates=certificates,
                new_certificates=derived,
            )
            final_plan = self._release_plan(repair_execution.lifecycle.plan_version)
            final_graph = reverification.derived_graph or repair_execution.lifecycle.actah_graph
            final_certificates = (*certificates_after, *derived)
            release_final = invariant("PRE_FINAL_GATE", True)
            release_final = bool(
                release_final
                and any(
                    item.certificate_type == "PLAN"
                    and item.plan_version_id == final_plan.plan_version_id
                    and item.release_eligibility == "ELIGIBLE"
                    and item.verification_status == "VERIFIED"
                    for item in derived
                )
            )
            record(
                "FINAL_GATE",
                "ACCEPTED" if release_final else "REJECTED",
                "FINAL_GATE_IS_SOLE_RELEASE_AUTHORITY",
            )
            if not release_final:
                raise ValueError("release certificate was not issued by Final Gate")
            return self._result(
                status=TransitionStatus.COMPLETED,
                selected_mode=selected_mode,
                plan_before=plan_version,
                plan_after=final_plan,
                graph_before=assurance_graph,
                graph_after=final_graph,
                certificates_before=certificates,
                certificates_after=final_certificates,
                invalidation=invalidation,
                mode_analysis=mode_analysis,
                repair_execution=repair_execution,
                reverification=reverification,
                repair_status=repair_status.value,
                release_eligible=True,
                pointer_updated=True,
                invariant_checks=invariant_checks,
                trace=trace,
                at_time=runtime_context.at_time,
            )
        except Exception as exc:
            record(
                failure_stage,
                "FAILED_CLOSED",
                type(exc).__name__,
                error_type=type(exc).__name__,
            )
            return self._result(
                status=TransitionStatus.FAILED_CLOSED,
                selected_mode=selected_mode,
                plan_before=plan_version,
                plan_after=None,
                graph_before=assurance_graph,
                graph_after=graph_after,
                certificates_before=certificates,
                certificates_after=certificates_after,
                invalidation=invalidation,
                mode_analysis=mode_analysis,
                repair_execution=repair_execution,
                reverification=reverification,
                repair_status=None,
                release_eligible=False,
                pointer_updated=False,
                invariant_checks=invariant_checks,
                trace=trace,
                at_time=runtime_context.at_time,
                failure_stage=failure_stage,
                failure_reasons=(type(exc).__name__, str(exc)),
            )

    @staticmethod
    def _validate_inputs(
        *,
        plan_version: PlanVersion,
        graph: ACTAHGraph,
        certificates: tuple[AssuranceCertificate, ...],
        event: AssuranceChangeEvent,
        context: AChamRuntimeContext,
    ) -> None:
        if graph.plan_version_id != plan_version.plan_version_id:
            raise ValueError("ACTAH and PlanVersion identity mismatch")
        if event.plan_version_id not in {None, plan_version.plan_version_id}:
            raise ValueError("event references another PlanVersion")
        if any(item.plan_version_id != plan_version.plan_version_id for item in certificates):
            raise ValueError("certificate references another PlanVersion")
        report = graph.validate(at_time=context.at_time)
        if report.errors:
            raise ValueError("ACTAH graph integrity validation failed")

    @staticmethod
    def _release_eligible(certificates: tuple[AssuranceCertificate, ...]) -> bool:
        return any(
            item.certificate_type == "PLAN"
            and item.verification_status == "VERIFIED"
            and item.release_eligibility == "ELIGIBLE"
            and item.revoked_at is None
            for item in certificates
        )

    @staticmethod
    def _repair_acceptance_status(execution: Any) -> RepairAcceptanceStatus:
        if execution.result.status == "REPAIR_ACCEPTED":
            return RepairAcceptanceStatus.ACCEPTED
        if execution.result.status == "REPAIR_FOUND_HITL_PENDING":
            return RepairAcceptanceStatus.HITL_PENDING
        if execution.verifications and any(
            item.final_gate_status not in {"released", "released_with_disclosures"}
            for item in execution.verifications
        ):
            return RepairAcceptanceStatus.FINAL_GATE_REJECTED
        if execution.result.exact_solution and execution.result.exact_solution.hard_constraints_satisfied:
            return RepairAcceptanceStatus.FEASIBLE
        return RepairAcceptanceStatus.CANDIDATE

    @staticmethod
    def _new_bundle(*, runtime_context: AChamRuntimeContext, repair_execution: Any) -> AssuranceBundle:
        lifecycle = repair_execution.lifecycle
        assert lifecycle is not None
        accepted = next(item for item in repair_execution.verifications if item.accepted)
        action_ids = tuple(str(item["action_id"]) for item in lifecycle.plan_version.plan_steps)
        action_verdicts = {item: "VERIFIED" for item in action_ids}
        obligations = {
            item.dependency_source_id: (
                "VERIFIED" if item.current_status == "VALID" else item.current_status
            )
            for item in lifecycle.dependencies
            if item.dependency_type in {"SAFETY_OBLIGATION", "RELEASE_OBLIGATION"}
        } or {"PLAN_RELEASE": "VERIFIED"}
        old_bundle = runtime_context.old_assurance_bundle
        old_snapshot_id = getattr(old_bundle, "snapshot_id", None)
        new_snapshot_id = lifecycle.plan_version.based_on_snapshot_id
        compatibility = runtime_context.snapshot_compatibility or {
            "compatible": old_snapshot_id == new_snapshot_id,
            "source_snapshot_id": old_snapshot_id,
            "target_snapshot_id": new_snapshot_id,
            "proof_hash": stable_hash(
                {"source": old_snapshot_id, "target": new_snapshot_id}
            ),
            "authority": "STATE_SOURCE",
        }
        normalized = lifecycle.normalized_runtime_result
        return AssuranceBundle(
            plan_version=lifecycle.plan_version,
            graph=lifecycle.actah_graph,
            dependencies=tuple(lifecycle.dependencies),
            certificates=tuple(lifecycle.certificates),
            certificate_dependencies=tuple(lifecycle.certificate_dependencies),
            dependency_completeness_assumption_satisfied=lifecycle.dependency_compilation.completeness_report.dependency_completeness_assumption_satisfied,
            dependency_compilation_hash=lifecycle.dependency_compilation.compilation_hash,
            snapshot_id=new_snapshot_id,
            snapshot_compatibility=compatibility,
            policy_bundle_version=normalized.policy_bundle_version or "unknown",
            resource_bundle_hash=normalized.resource_bundle_version or "unknown",
            verifier_versions=dict(normalized.verifier_versions),
            action_catalog_version=stable_hash(list(runtime_context.action_catalog)),
            confirmation_context=runtime_context.confirmation_context or {},
            action_verdicts=action_verdicts,
            obligation_verdicts=obligations,
            escp_status=accepted.escp_status,
            safety_status=accepted.safety_status,
            hitl_status=accepted.hitl_status,
            final_gate_status=accepted.final_gate_status,
            release_eligibility=accepted.release_eligibility,
            created_at=runtime_context.at_time,
            state_snapshot=runtime_context.state_snapshot,
        )

    @staticmethod
    def _release_plan(plan: PlanVersion) -> PlanVersion:
        payload = plan.to_dict()
        payload.update(
            {
                "verification_status": "VERIFIED",
                "release_status": "ELIGIBLE",
                "plan_hash": "",
            }
        )
        payload["plan_hash"] = stable_record_hash(plan_hash_projection(payload))
        return PlanVersion(**payload)

    @staticmethod
    def _result(
        *,
        status: TransitionStatus,
        selected_mode: str,
        plan_before: PlanVersion,
        plan_after: PlanVersion | None,
        graph_before: ACTAHGraph,
        graph_after: ACTAHGraph,
        certificates_before: tuple[AssuranceCertificate, ...],
        certificates_after: tuple[AssuranceCertificate, ...],
        invalidation: Any,
        mode_analysis: Any,
        repair_execution: Any,
        reverification: Any,
        repair_status: str | None,
        release_eligible: bool,
        pointer_updated: bool,
        invariant_checks: list[dict[str, Any]],
        trace: list[TransitionTraceEntry],
        at_time: str,
        failure_stage: str | None = None,
        failure_reasons: tuple[str, ...] = (),
    ) -> AChamTransitionResult:
        old_ids = {item.certificate_id for item in certificates_before}
        new_ids = tuple(
            sorted(
                item.certificate_id
                for item in certificates_after
                if item.certificate_id not in old_ids
            )
        )
        revoked = tuple(
            sorted(
                item.certificate_id
                for item in certificates_after
                if item.verification_status == "REVOKED"
            )
        )
        statuses = {
            item.certificate_id: certificate_lifecycle_status(
                item, at_time=at_time
            ).value
            for item in certificates_after
        }
        result = AChamTransitionResult(
            transition_id=f"ACHAM_{stable_hash({'plan': plan_before.plan_version_id, 'event': getattr(getattr(invalidation, 'event', None), 'event_id', 'INPUT_FAILURE'), 'mode': selected_mode})[:24].upper()}",
            status=status.value,
            selected_mode=selected_mode,
            plan_version_before=plan_before,
            plan_version_after=plan_after,
            graph_before=graph_before,
            graph_after=graph_after,
            certificates_before=tuple(certificates_before),
            certificates_after=tuple(certificates_after),
            certificate_statuses=statuses,
            invalidation_result=invalidation,
            mode_analysis=mode_analysis,
            marp_execution=repair_execution,
            reverification_outcome=reverification,
            repair_acceptance_status=repair_status,
            release_eligible=release_eligible,
            current_plan_pointer_updated=pointer_updated,
            new_certificate_ids=new_ids,
            revoked_certificate_ids=revoked,
            proof_fragments_reused=tuple(
                sorted(
                    getattr(
                        getattr(reverification, "result", None),
                        "reused_source_certificate_ids",
                        (),
                    )
                )
            ),
            proof_fragments_reverified=tuple(
                sorted(
                    getattr(
                        getattr(reverification, "result", None),
                        "reverified_action_ids",
                        (),
                    )
                )
            ),
            invariant_checks=tuple(invariant_checks),
            failure_stage=failure_stage,
            failure_reasons=tuple(failure_reasons),
            trace=tuple(trace),
            result_hash="",
        )
        return replace(result, result_hash=stable_hash(result.semantic_dict()))


__all__ = ["AChamEngine"]
