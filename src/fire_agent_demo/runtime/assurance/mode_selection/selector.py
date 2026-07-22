"""The single canonical deterministic four-mode selector."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from ..contracts import PlanVersion
from ..contracts.common import stable_hash, utc_iso
from ..graph import ACTAHGraph
from ..invalidation import InvalidationPropagationResult
from .config import ModeSelectionConfig
from .contracts import (
    AlternativeSupportAnalysis,
    AssuranceCutAnalysis,
    AssuranceDominatorAnalysis,
    AssuranceModeDecision,
    DecisionTraceEntry,
    GlobalAssumptionAnalysis,
    HardInvariantAnalysis,
    ImpactFeatures,
    LocalRepairFeasibility,
    RecommendedNextStage,
    SegmentAnalysis,
)
from .enums import AssuranceResponseMode, DecisionStatus, FeasibilityStatus


class AssuranceModeSelector:
    """Select scope only; this class cannot execute, repair, or issue authority."""

    def __init__(self, config: ModeSelectionConfig | None = None) -> None:
        self.config = config or ModeSelectionConfig()

    @staticmethod
    def _recommendation(
        mode: AssuranceResponseMode,
        *,
        affected_scope: tuple[str, ...],
        hard_obligations: tuple[str, ...],
    ) -> RecommendedNextStage:
        stage = {
            AssuranceResponseMode.NO_OP: "NO_REPAIR_STAGE_REQUIRED",
            AssuranceResponseMode.LOCAL_REPAIR: "PROMPT_8_LOCAL_MARP_SCOPE",
            AssuranceResponseMode.GLOBAL_REPLAN: "PROMPT_8_GLOBAL_MARP_OR_FULL_FALLBACK",
            AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK: "BLOCK_RELEASE_AND_EXECUTION",
        }[mode]
        return RecommendedNextStage(
            recommended_next_stage=stage,
            required_inputs=("PlanVersion", "PropagationResult", "ACTAH"),
            required_constraints=hard_obligations,
            affected_scope=affected_scope,
            must_preserve=("SafetyAuthority", "HITLAuthority", "FinalGateAuthority"),
            must_not_execute=(
                "PLAN_REPAIR",
                "CERTIFICATE_REISSUE",
                "REAL_WORLD_EXECUTION",
            ),
        )

    def select(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        impact_features: ImpactFeatures,
        segment_analysis: SegmentAnalysis,
        cut_analysis: AssuranceCutAnalysis,
        dominator_analysis: AssuranceDominatorAnalysis,
        local_feasibility: LocalRepairFeasibility,
        global_assumptions: GlobalAssumptionAnalysis,
        alternative_analysis: AlternativeSupportAnalysis,
        hard_invariants: HardInvariantAnalysis,
        at_time: Any | None = None,
    ) -> AssuranceModeDecision:
        timestamp = utc_iso(at_time or propagation_result.event.received_at)
        propagation_hash_valid = propagation_result.propagation_hash == stable_hash(
            propagation_result.semantic_dict()
        )
        graph_matches = (
            graph.fingerprint() == propagation_result.graph_fingerprint_after
            and cut_analysis.graph_fingerprint == graph.fingerprint()
            and dominator_analysis.graph_fingerprint == graph.fingerprint()
        )
        plan_matches = bool(
            graph.plan_version_id == plan_version.plan_version_id
            and propagation_result.event.plan_version_id
            in {None, plan_version.plan_version_id}
        )
        propagation_valid = bool(
            propagation_hash_valid
            and not propagation_result.errors
            and propagation_result.status in {"COMPLETED", "REJECTED"}
        )
        audited_unrelated = bool(
            propagation_result.status == "REJECTED"
            and propagation_result.event.payload.get("audited_unrelated") is True
            and propagation_result.event.authority_level
            in {
                "STATE_SOURCE",
                "RULE_AUTHORITY",
                "EVIDENCE_SOURCE",
                "HITL_AUTHORITY",
                "SAFETY_AUTHORITY",
                "FINAL_GATE_AUTHORITY",
            }
            and not propagation_result.direct_invalidation_result.matched_dependency_ids
            and not propagation_result.affected_action_ids
            and not propagation_result.errors
        )
        analyses_complete = all(
            (
                segment_analysis.analysis_complete,
                cut_analysis.analysis_complete,
                dominator_analysis.analysis_complete,
                alternative_analysis.analysis_complete,
                global_assumptions.analysis_complete,
            )
        )
        completeness_ok = audited_unrelated or bool(
            propagation_result.dependency_completeness_assumption_satisfied
            and propagation_result.theorem_preconditions_satisfied
        )
        input_fail = not (
            propagation_valid
            and graph_matches
            and plan_matches
            and analyses_complete
            and completeness_ok
        )
        immediate = bool(
            impact_features.hard_block_detected
            or hard_invariants.immediate_block_required
            or impact_features.currently_executing_action_affected
            or hard_invariants.currently_executing_violation
            or hard_invariants.next_step_violation
            or impact_features.unknown_critical_count
            or impact_features.conflicted_critical_count
        )
        no_impact = bool(
            not input_fail
            and not immediate
            and not impact_features.critical_assurance_lost
            and impact_features.affected_action_count == 0
            and impact_features.affected_step_count == 0
            and impact_features.invalidated_obligation_count == 0
            and impact_features.revoked_certificate_count == 0
            and impact_features.recheck_required_certificate_count == 0
            and not impact_features.release_obligation_loss
            and not propagation_result.release_eligibility_changed
            and not any(
                (
                    impact_features.resource_bundle_changed,
                    impact_features.policy_bundle_changed,
                    impact_features.rule_bundle_changed,
                    impact_features.action_catalog_changed,
                )
            )
        )
        all_paths_lost = bool(
            cut_analysis.targets
            and any(
                target.alternative_paths_remaining == 0 and target.minimal_cut_sets
                for target in cut_analysis.targets
            )
            and impact_features.critical_assurance_lost
        )
        global_match = bool(
            cut_analysis.critical_cut_hits
            or dominator_analysis.invalidated_critical_dominator_ids
            or global_assumptions.failed_assumption_ids
            or (
                segment_analysis.independent_affected_regions > 1
                and impact_features.critical_assurance_lost
            )
            or local_feasibility.feasibility_status
            == FeasibilityStatus.INFEASIBLE.value
            or all_paths_lost
            or any(
                (
                    impact_features.resource_bundle_changed,
                    impact_features.policy_bundle_changed,
                    impact_features.rule_bundle_changed,
                    impact_features.action_catalog_changed,
                )
            )
        )
        local_match = bool(
            not immediate
            and not cut_analysis.critical_cut_hits
            and not dominator_analysis.invalidated_critical_dominator_ids
            and not global_assumptions.failed_assumption_ids
            and local_feasibility.feasibility_status == FeasibilityStatus.FEASIBLE.value
            and segment_analysis.independent_affected_regions == 1
        )

        if input_fail:
            mode = (
                AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK
                if immediate
                else AssuranceResponseMode.GLOBAL_REPLAN
            )
            decision_status = DecisionStatus.FAIL_CLOSED
        elif immediate:
            mode = AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK
            decision_status = DecisionStatus.DECIDED
        elif no_impact:
            mode = AssuranceResponseMode.NO_OP
            decision_status = DecisionStatus.DECIDED
        elif global_match:
            mode = AssuranceResponseMode.GLOBAL_REPLAN
            decision_status = DecisionStatus.DECIDED
        elif local_match:
            mode = AssuranceResponseMode.LOCAL_REPAIR
            decision_status = DecisionStatus.DECIDED
        else:
            mode = (
                AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK
                if immediate
                else AssuranceResponseMode.GLOBAL_REPLAN
            )
            decision_status = DecisionStatus.FAIL_CLOSED

        reasons: set[str] = set(hard_invariants.reason_codes)
        if audited_unrelated:
            reasons.add("AUDITED_UNRELATED_EVENT")
        if input_fail:
            reasons.add("INVALID_INPUT_FAIL_CLOSED")
            if not propagation_valid:
                reasons.add(
                    "PROPAGATION_HASH_MISMATCH"
                    if not propagation_hash_valid
                    else "PROPAGATION_RESULT_INVALID"
                )
            if not graph_matches:
                reasons.add("GRAPH_VERSION_MISMATCH")
            if not plan_matches:
                reasons.add("PLAN_VERSION_MISMATCH")
            if not analyses_complete:
                reasons.add("ANALYSIS_INCOMPLETE")
            if not completeness_ok:
                reasons.add("DEPENDENCY_COMPLETENESS_UNSATISFIED")
        if mode is AssuranceResponseMode.NO_OP:
            reasons.update({"NO_RELEVANT_ASSURANCE_IMPACT", "NO_CRITICAL_SCOPE_CHANGE"})
        if cut_analysis.critical_cut_hits:
            reasons.add("CRITICAL_CUT_HIT")
        if dominator_analysis.invalidated_critical_dominator_ids:
            reasons.add("CRITICAL_DOMINATOR_INVALIDATED")
        if global_assumptions.failed_assumption_ids:
            reasons.add("GLOBAL_ASSUMPTION_INVALIDATED")
        if segment_analysis.independent_affected_regions > 1:
            reasons.add("MULTIPLE_CRITICAL_SEGMENTS")
        if local_feasibility.feasibility_status == FeasibilityStatus.INFEASIBLE.value:
            reasons.add("LOCAL_REPAIR_INFEASIBLE")
        if all_paths_lost:
            reasons.add("ALL_ALTERNATIVE_PATHS_LOST")
        if impact_features.resource_bundle_changed:
            reasons.add("GLOBAL_RESOURCE_INCOMPATIBILITY")
        if impact_features.policy_bundle_changed:
            reasons.add("GLOBAL_POLICY_INCOMPATIBILITY")
        if impact_features.rule_bundle_changed and not cut_analysis.critical_cut_hits:
            reasons.add("GLOBAL_RULE_INCOMPATIBILITY")
        if impact_features.action_catalog_changed:
            reasons.add("GLOBAL_ACTION_CATALOG_INCOMPATIBILITY")
        if (
            impact_features.release_obligation_loss
            and mode is AssuranceResponseMode.GLOBAL_REPLAN
        ):
            reasons.add("PLAN_RELEASE_STRUCTURE_INVALID")
        if mode is AssuranceResponseMode.LOCAL_REPAIR:
            reasons.update(
                {
                    "LOCAL_SEGMENT_IDENTIFIED",
                    "PREFIX_SUFFIX_PRESERVABLE",
                    "GLOBAL_ASSUMPTIONS_PRESERVED",
                }
            )
            if alternative_analysis.valid_alternative_support_ids:
                reasons.add("ALTERNATIVE_SUPPORT_AVAILABLE")
            if alternative_analysis.valid_alternative_action_ids:
                reasons.add("ALTERNATIVE_ACTION_AVAILABLE")
        if decision_status is DecisionStatus.FAIL_CLOSED and not input_fail:
            reasons.add("CRITICAL_UNCERTAINTY_FAIL_CLOSED")

        checks = (
            (
                "RULE_INPUT_001",
                "all input identities and analyses are complete",
                input_fail,
                {
                    "propagation_valid": propagation_valid,
                    "graph_matches": graph_matches,
                    "plan_matches": plan_matches,
                    "analyses_complete": analyses_complete,
                    "completeness_ok": completeness_ok,
                },
            ),
            (
                "RULE_IMMEDIATE_001",
                "an immediate safety invariant requires blocking",
                immediate,
                {
                    "hard_block_detected": impact_features.hard_block_detected,
                    "immediate_block_required": hard_invariants.immediate_block_required,
                    "currently_executing_action_affected": impact_features.currently_executing_action_affected,
                    "next_step_violation": hard_invariants.next_step_violation,
                    "unknown_critical_count": impact_features.unknown_critical_count,
                    "conflicted_critical_count": impact_features.conflicted_critical_count,
                },
            ),
            (
                "RULE_NO_OP_001",
                "the event has no material assurance impact",
                no_impact,
                {
                    "critical_assurance_lost": impact_features.critical_assurance_lost,
                    "affected_action_count": impact_features.affected_action_count,
                    "affected_step_count": impact_features.affected_step_count,
                    "invalidated_obligation_count": impact_features.invalidated_obligation_count,
                    "revoked_certificate_count": impact_features.revoked_certificate_count,
                    "release_eligibility_changed": propagation_result.release_eligibility_changed,
                },
            ),
            (
                "RULE_GLOBAL_001",
                "global replan conditions are present",
                global_match,
                {
                    "critical_cut_hit_count": len(cut_analysis.critical_cut_hits),
                    "invalidated_critical_dominator_count": len(
                        dominator_analysis.invalidated_critical_dominator_ids
                    ),
                    "failed_global_assumption_count": len(
                        global_assumptions.failed_assumption_ids
                    ),
                    "independent_affected_regions": segment_analysis.independent_affected_regions,
                    "local_feasibility_status": local_feasibility.feasibility_status,
                    "all_paths_lost": all_paths_lost,
                },
            ),
            (
                "RULE_LOCAL_001",
                "bounded local feasibility is established",
                local_match,
                {
                    "local_feasibility_status": local_feasibility.feasibility_status,
                    "independent_affected_regions": segment_analysis.independent_affected_regions,
                    "critical_cut_hit_count": len(cut_analysis.critical_cut_hits),
                    "invalidated_critical_dominator_count": len(
                        dominator_analysis.invalidated_critical_dominator_ids
                    ),
                    "failed_global_assumption_count": len(
                        global_assumptions.failed_assumption_ids
                    ),
                },
            ),
            (
                "RULE_FALLBACK_001",
                "remaining uncertainty is handled fail closed",
                not any((input_fail, immediate, no_impact, global_match, local_match)),
                {
                    "input_fail": input_fail,
                    "immediate": immediate,
                    "no_impact": no_impact,
                    "global_match": global_match,
                    "local_match": local_match,
                },
            ),
        )
        selected_order = {
            AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK: 2,
            AssuranceResponseMode.NO_OP: 3,
            AssuranceResponseMode.GLOBAL_REPLAN: 4,
            AssuranceResponseMode.LOCAL_REPAIR: 5,
        }[mode]
        if input_fail:
            selected_order = 1
        trace = tuple(
            DecisionTraceEntry(
                rule_id=rule_id,
                evaluation_order=index,
                condition=condition,
                input_values={**input_values, "matched": matched},
                result="MATCHED" if matched else "NOT_MATCHED",
                evidence_object_ids=tuple(
                    sorted(
                        set(
                            propagation_result.direct_invalidation_result.matched_dependency_ids
                        )
                    )
                ),
                overridden_by_higher_priority_rule=bool(
                    matched and index > selected_order
                ),
                timestamp=timestamp,
            )
            for index, (rule_id, condition, matched, input_values) in enumerate(
                checks, 1
            )
        )
        affected_scope = tuple(
            sorted(
                set(propagation_result.affected_plan_step_ids)
                | set(propagation_result.affected_downstream_step_ids)
            )
        )
        identity = {
            "plan_version_id": plan_version.plan_version_id,
            "event_id": propagation_result.event.event_id,
            "propagation_hash": propagation_result.propagation_hash,
            "graph_fingerprint": graph.fingerprint(),
            "selector_version": self.config.selector_version,
            "config_hash": self.config.config_hash(),
        }
        direct_causes = tuple(
            sorted(
                {propagation_result.event.event_id}
                | set(
                    propagation_result.direct_invalidation_result.matched_dependency_ids
                )
            )
        )
        draft = AssuranceModeDecision(
            decision_id=f"AMODE_{stable_hash(identity)[:24].upper()}",
            plan_id=plan_version.plan_id,
            plan_version_id=plan_version.plan_version_id,
            event_id=propagation_result.event.event_id,
            propagation_run_id=propagation_result.propagation_run_id,
            selected_mode=mode.value,
            decision_status=decision_status.value,
            mode_confidence_status=decision_status.value,
            direct_causes=direct_causes,
            reason_codes=tuple(sorted(reasons)),
            affected_obligation_ids=tuple(
                sorted(
                    set(propagation_result.invalidated_obligation_ids)
                    | set(propagation_result.unknown_obligation_ids)
                    | set(propagation_result.conflicted_obligation_ids)
                )
            ),
            affected_action_ids=propagation_result.affected_action_ids,
            affected_plan_step_ids=propagation_result.affected_plan_step_ids,
            affected_downstream_step_ids=propagation_result.affected_downstream_step_ids,
            critical_cut_hits=tuple(
                cut.cut_id for cut in cut_analysis.critical_cut_hits
            ),
            dominator_hits=dominator_analysis.invalidated_critical_dominator_ids,
            hard_invariant_violations=hard_invariants.violated_invariants,
            available_alternative_supports=tuple(
                sorted(
                    set(alternative_analysis.valid_alternative_support_ids)
                    | set(alternative_analysis.valid_alternative_action_ids)
                )
            ),
            local_repair_feasibility=local_feasibility,
            global_assumption_failures=global_assumptions.failed_assumption_ids,
            immediate_block_reasons=hard_invariants.reason_codes,
            dependency_completeness_assumption_satisfied=completeness_ok,
            graph_fingerprint=graph.fingerprint(),
            propagation_hash=propagation_result.propagation_hash,
            cut_analysis_hash=cut_analysis.analysis_hash,
            dominator_analysis_hash=dominator_analysis.analysis_hash,
            local_feasibility_hash=local_feasibility.analysis_hash,
            selector_name=self.config.selector_name,
            selector_version=self.config.selector_version,
            config_hash=self.config.config_hash(),
            decision_trace=trace,
            recommendation=self._recommendation(
                mode,
                affected_scope=affected_scope,
                hard_obligations=local_feasibility.hard_obligations_to_restore,
            ),
            decision_hash="",
            created_at=timestamp,
        )
        return replace(draft, decision_hash=stable_hash(draft.semantic_dict()))


__all__ = ["AssuranceModeSelector"]
