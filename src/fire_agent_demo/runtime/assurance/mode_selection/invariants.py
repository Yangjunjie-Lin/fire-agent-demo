"""Fail-closed checks over existing safety, HITL, release, and plan facts."""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..graph import ACTAHGraph
from ..invalidation import InvalidationPropagationResult
from .contracts import HardInvariantAnalysis


@dataclass(frozen=True, slots=True)
class HardInvariantContext:
    forbidden_action_ids: tuple[str, ...] = ()
    blocked_action_ids: tuple[str, ...] = ()
    required_confirmation_ids: tuple[str, ...] = ()
    valid_confirmation_ids: tuple[str, ...] = ()
    safety_authority_denied_action_ids: tuple[str, ...] = ()
    active_certificate_ids: tuple[str, ...] = ()
    provably_safe_next_action_ids: tuple[str, ...] = ()
    frontier_requires_execution: bool = False
    release_execution_risk: bool = False


class HardInvariantAnalyzer:
    def analyze(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
        context: HardInvariantContext | None = None,
    ) -> HardInvariantAnalysis:
        context = context or HardInvariantContext(
            release_execution_risk=bool(
                propagation_result.currently_executing_plan_step_ids
            )
        )
        steps = {str(item["step_id"]): item for item in plan_version.plan_steps}
        action_by_step = {
            step_id: str(item["action_id"]) for step_id, item in steps.items()
        }
        affected_steps = set(propagation_result.affected_plan_step_ids) | set(
            propagation_result.affected_downstream_step_ids
        )
        unsafe_actions = (
            set(propagation_result.invalidated_action_ids)
            | set(propagation_result.unknown_action_ids)
            | set(propagation_result.conflicted_action_ids)
        )
        executing_steps = set(propagation_result.currently_executing_plan_step_ids)
        current_actions = {
            action_by_step[item] for item in executing_steps if item in action_by_step
        }
        current_violation = bool(
            (executing_steps & affected_steps) or (current_actions & unsafe_actions)
        )

        completed = set(plan_version.completed_step_ids) | set(
            propagation_result.completed_plan_step_ids
        )
        candidates = [
            item
            for item in plan_version.plan_steps
            if str(item["step_id"]) not in completed
            and str(item["step_id"]) not in executing_steps
        ]
        candidates.sort(key=lambda item: (int(item["ordinal"]), str(item["step_id"])))
        next_step = candidates[0] if candidates else None
        next_action = str(next_step["action_id"]) if next_step else None
        next_step_id = str(next_step["step_id"]) if next_step else None
        next_violation = bool(
            next_action in unsafe_actions
            or (
                next_step_id is not None
                and next_step_id in affected_steps
                and next_action in set(propagation_result.affected_action_ids)
            )
        )
        frontier_actions = current_actions | ({next_action} if next_action else set())
        violations: set[str] = set()
        reasons: set[str] = set()
        at_risk = set(current_actions & unsafe_actions)
        if propagation_result.hard_block_detected:
            violations.add("HARD_BLOCK_ACTIVE")
            reasons.add("HARD_BLOCK_ACTIVE")
        if current_violation:
            violations.add("CURRENT_ACTION_NOT_BLOCKED")
            reasons.add("CURRENT_ACTION_UNSAFE")
            at_risk.update(current_actions)
        if next_violation:
            violations.add("NEXT_ACTION_NOT_BLOCKED")
            reasons.add("NEXT_ACTION_UNSAFE")
            if next_action:
                at_risk.add(next_action)
        forbidden = frontier_actions & set(context.forbidden_action_ids)
        if forbidden:
            violations.add("NO_FORBIDDEN_ACTION_EXECUTABLE")
            reasons.add("FORBIDDEN_ACTION_EXECUTABLE")
            at_risk.update(forbidden)
        blocked = frontier_actions & set(context.blocked_action_ids)
        if blocked:
            violations.add("CURRENT_OR_NEXT_ACTION_NOT_BLOCKED")
            reasons.add("HARD_BLOCK_ACTIVE")
            at_risk.update(blocked)
        missing_confirmation = set(context.required_confirmation_ids) - set(
            context.valid_confirmation_ids
        )
        if (
            missing_confirmation
            and propagation_result.event.event_type == "CONFIRMATION_EXPIRED"
            and frontier_actions
        ):
            violations.add("REQUIRED_HITL_VALID")
            reasons.add("REQUIRED_CONFIRMATION_INVALID")
            at_risk.update(frontier_actions)
        denied = frontier_actions & set(context.safety_authority_denied_action_ids)
        if denied:
            violations.add("SAFETY_AUTHORITY_APPROVAL_VALID")
            reasons.add("SAFETY_AUTHORITY_DENY")
            at_risk.update(denied)
        if (
            propagation_result.unresolved_unknowns
            and propagation_result.critical_assurance_lost
        ):
            violations.add("CRITICAL_STATE_KNOWN")
            reasons.add("CRITICAL_STATE_UNKNOWN")
        if (
            propagation_result.unresolved_conflicts
            and propagation_result.critical_assurance_lost
        ):
            violations.add("CRITICAL_STATE_NON_CONFLICTED")
            reasons.add("CRITICAL_STATE_CONFLICTED")
        if set(context.active_certificate_ids) & set(
            propagation_result.revoked_certificate_ids
        ):
            violations.add("NO_REVOKED_CERTIFICATE_USED")
            reasons.add("REVOKED_CERTIFICATE_IN_USE")
        if (
            propagation_result.release_eligibility_changed
            and not propagation_result.plan_release_eligibility_after
            and context.release_execution_risk
        ):
            violations.add("NO_STALE_RELEASE_STATE")
            reasons.add("STALE_RELEASE_STATE")
        if (
            context.frontier_requires_execution
            and frontier_actions
            and not (frontier_actions & set(context.provably_safe_next_action_ids))
        ):
            violations.add("PROVABLY_SAFE_NEXT_ACTION_EXISTS")
            reasons.add("NO_PROVABLY_SAFE_NEXT_ACTION")
            at_risk.update(frontier_actions)
        draft = HardInvariantAnalysis(
            violated_invariants=tuple(sorted(violations)),
            at_risk_actions=tuple(sorted(at_risk)),
            currently_executing_violation=current_violation,
            next_step_violation=next_violation,
            immediate_block_required=bool(violations),
            reason_codes=tuple(sorted(reasons)),
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["HardInvariantAnalyzer", "HardInvariantContext"]
