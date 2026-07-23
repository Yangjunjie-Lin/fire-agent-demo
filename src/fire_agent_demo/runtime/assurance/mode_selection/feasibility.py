"""Conservative local-repair feasibility analysis without performing repair."""

from __future__ import annotations

from dataclasses import replace

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..invalidation import InvalidationPropagationResult
from .contracts import (
    AlternativeSupportAnalysis,
    AssuranceCutAnalysis,
    AssuranceDominatorAnalysis,
    GlobalAssumptionAnalysis,
    HardInvariantAnalysis,
    LocalRepairFeasibility,
    SegmentAnalysis,
)
from .enums import FeasibilityStatus


class LocalRepairFeasibilityAnalyzer:
    def analyze(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        plan_version: PlanVersion,
        segment_analysis: SegmentAnalysis,
        cut_analysis: AssuranceCutAnalysis,
        dominator_analysis: AssuranceDominatorAnalysis,
        alternative_analysis: AlternativeSupportAnalysis,
        global_assumptions: GlobalAssumptionAnalysis,
        hard_invariants: HardInvariantAnalysis,
    ) -> LocalRepairFeasibility:
        step_ordinal = {
            str(item["step_id"]): int(item["ordinal"])
            for item in plan_version.plan_steps
        }
        affected = set(propagation_result.affected_plan_step_ids) | set(
            propagation_result.affected_downstream_step_ids
        )
        all_steps = tuple(
            str(item["step_id"])
            for item in sorted(
                plan_version.plan_steps,
                key=lambda value: (int(value["ordinal"]), str(value["step_id"])),
            )
        )
        if affected:
            minimum = min(
                step_ordinal[item] for item in affected if item in step_ordinal
            )
            maximum = max(
                step_ordinal[item] for item in affected if item in step_ordinal
            )
            prefix = tuple(
                item
                for item in all_steps
                if step_ordinal[item] < minimum and item not in affected
            )
            suffix = tuple(
                item
                for item in all_steps
                if step_ordinal[item] > maximum and item not in affected
            )
        else:
            prefix = tuple(all_steps)
            suffix = ()

        obligations = tuple(
            sorted(
                set(propagation_result.invalidated_obligation_ids)
                | set(propagation_result.unknown_obligation_ids)
                | set(propagation_result.conflicted_obligation_ids)
            )
        )
        state_refreshes = (
            (propagation_result.event.subject_id,)
            if propagation_result.event.subject_type == "DYNAMIC_STATE"
            and propagation_result.event.new_status in {"UNKNOWN", "CONFLICTED"}
            else ()
        )
        evidence_refreshes = (
            (propagation_result.event.subject_id,)
            if propagation_result.event.subject_type == "EVIDENCE"
            else ()
        )
        required_hitl = (
            (propagation_result.event.subject_id,)
            if propagation_result.event.subject_type == "HUMAN_CONFIRMATION"
            else ()
        )
        blockers: set[str] = set()
        incomplete = not all(
            (
                propagation_result.dependency_completeness_assumption_satisfied,
                segment_analysis.analysis_complete,
                cut_analysis.analysis_complete,
                dominator_analysis.analysis_complete,
                alternative_analysis.analysis_complete,
                global_assumptions.analysis_complete,
            )
        )
        if not affected:
            status = FeasibilityStatus.UNKNOWN
            blockers.add("NO_AFFECTED_SCOPE")
        elif incomplete:
            status = FeasibilityStatus.UNKNOWN
            blockers.add("ANALYSIS_INCOMPLETE")
        elif hard_invariants.immediate_block_required:
            status = FeasibilityStatus.INFEASIBLE
            blockers.update(hard_invariants.reason_codes or ("HARD_BLOCK_ACTIVE",))
        elif cut_analysis.critical_cut_hits:
            status = FeasibilityStatus.INFEASIBLE
            blockers.add("CRITICAL_CUT_HIT")
        elif dominator_analysis.invalidated_critical_dominator_ids:
            status = FeasibilityStatus.INFEASIBLE
            blockers.add("CRITICAL_DOMINATOR_INVALIDATED")
        elif global_assumptions.failed_assumption_ids:
            status = FeasibilityStatus.INFEASIBLE
            blockers.add("GLOBAL_ASSUMPTION_INVALIDATED")
        elif global_assumptions.uncertain_assumption_ids:
            status = FeasibilityStatus.UNKNOWN
            blockers.add("LOCAL_REPAIR_UNCERTAIN")
        elif len(segment_analysis.segments) != 1:
            status = FeasibilityStatus.INFEASIBLE
            blockers.add("AFFECTED_SCOPE_NOT_LOCAL")
            if len(segment_analysis.segments) > 1:
                blockers.add("MULTIPLE_CRITICAL_SEGMENTS")
        elif not (
            alternative_analysis.valid_alternative_action_ids
            or alternative_analysis.valid_alternative_support_ids
        ):
            status = FeasibilityStatus.INFEASIBLE
            blockers.add("NO_VALID_ALTERNATIVE")
        else:
            status = FeasibilityStatus.FEASIBLE

        draft = LocalRepairFeasibility(
            feasible=status is FeasibilityStatus.FEASIBLE,
            feasibility_status=status.value,
            affected_segments=tuple(
                item.segment_id for item in segment_analysis.segments
            ),
            candidate_replacement_actions=alternative_analysis.valid_alternative_action_ids,
            candidate_alternative_supports=alternative_analysis.valid_alternative_support_ids,
            preservable_prefix=prefix,
            preservable_suffix=suffix,
            hard_obligations_to_restore=obligations,
            required_state_refreshes=state_refreshes,
            required_evidence_refreshes=evidence_refreshes,
            required_hitl=required_hitl,
            global_constraints_preserved=not (
                global_assumptions.failed_assumption_ids
                or global_assumptions.uncertain_assumption_ids
            ),
            blocking_reasons=tuple(sorted(blockers)),
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["LocalRepairFeasibilityAnalyzer"]
