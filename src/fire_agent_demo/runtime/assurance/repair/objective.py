"""MARP's fixed eight-cost objective and deterministic tie breaking."""

from __future__ import annotations

from typing import Any

from .contracts import MARPCandidateAction, MARPCostBreakdown, MARPProblem


def _ordered(plan: dict[str, Any] | None) -> list[str]:
    if not isinstance(plan, dict):
        return []
    return [str(item) for item in plan.get("ordered_action_ids", ())]


def _dependency_map(plan: dict[str, Any] | None) -> dict[str, tuple[str, ...]]:
    if not isinstance(plan, dict):
        return {}
    return {
        str(item.get("action_id")): tuple(
            sorted(str(value) for value in item.get("depends_on", ()))
        )
        for item in plan.get("dependencies", ())
        if isinstance(item, dict) and item.get("action_id")
    }


def _candidate_by_id(problem: MARPProblem) -> dict[str, MARPCandidateAction]:
    return {item.action_id: item for item in problem.candidate_actions}


def _constraint_items(problem: MARPProblem, kind: str) -> list[dict[str, Any]]:
    return [item for item in problem.soft_objectives if str(item.get("type")) == kind]


def evaluate_plan_cost(
    problem: MARPProblem, candidate_plan: dict[str, Any] | None
) -> MARPCostBreakdown:
    """Return a deterministic decomposition; hard constraints are evaluated elsewhere."""

    config = problem.cost_config
    original = [str(item.get("action_id")) for item in problem.original_steps]
    candidate = _ordered(candidate_plan)
    original_set = set(original)
    candidate_set = set(candidate)
    action_edit = 0
    delete_count = 0
    replace_count = 0
    reorder_count = 0
    parameter_count = 0
    predecessor_count = 0
    for index, action_id in enumerate(original):
        if index >= len(candidate):
            delete_count += 1
            continue
        selected = candidate[index]
        if selected != action_id:
            replace_count += 1
        elif candidate.index(action_id) != index:
            reorder_count += 1
    for action_id in original_set & candidate_set:
        if original.index(action_id) != candidate.index(action_id):
            reorder_count += 1
    action_by_step = {
        str(item.get("step_id")): str(item.get("action_id"))
        for item in problem.original_steps
        if item.get("step_id") and item.get("action_id")
    }
    original_deps = {
        str(item.get("action_id")): tuple(
            sorted(
                action_by_step.get(str(value), str(value))
                for value in (
                    *item.get("dependency_step_ids", ()),
                    *item.get("predecessor_step_ids", ()),
                )
            )
        )
        for item in problem.original_steps
        if item.get("action_id")
    }
    candidate_deps = _dependency_map(candidate_plan)
    for action_id in original_set & candidate_set:
        if candidate_deps.get(action_id, ()) != original_deps.get(action_id, ()):
            predecessor_count += 1
    action_edit = (
        delete_count * config.action_delete_cost
        + replace_count * config.action_replace_cost
        + reorder_count * config.action_reorder_cost
        + parameter_count * config.action_parameter_change_cost
        + predecessor_count * config.predecessor_change_cost
    )

    candidates_by_id = _candidate_by_id(problem)
    new_action = sum(
        candidates_by_id[action_id].new_action_cost
        for action_id in candidate
        if action_id in candidates_by_id and action_id not in original_set
    )
    evidence_count = sum(
        len(candidates_by_id[action_id].required_evidence)
        for action_id in candidate
        if action_id in candidates_by_id
    )
    state_count = sum(
        len(candidates_by_id[action_id].required_state)
        for action_id in candidate
        if action_id in candidates_by_id
    )
    hitl_count = sum(
        len(candidates_by_id[action_id].required_confirmations)
        for action_id in candidate
        if action_id in candidates_by_id
    )
    evidence_cost = evidence_count * config.evidence_acquisition_cost
    state_cost = state_count * config.state_refresh_cost
    hitl_cost = hitl_count * config.hitl_cost
    changed = candidate != original
    reverification_scope = str(
        next(
            (
                item.get("scope")
                for item in _constraint_items(problem, "reverification_scope")
            ),
            "NONE" if not changed else "ENTIRE_PLAN",
        )
    )
    scope_factor = {
        "NONE": 0,
        "ACTION": max(1, len(candidate)),
        "SEGMENT": max(1, len(problem.mutable_step_ids)),
        "ENTIRE_PLAN": max(1, len(problem.original_steps)),
    }.get(reverification_scope, 1)
    reverification_cost = scope_factor * config.reverification_cost
    potentially_lost = len(original_set - candidate_set)
    certificate_loss_cost = potentially_lost * config.certificate_loss_cost
    residual_risk = round(
        sum(
            candidates_by_id[action_id].estimated_residual_risk
            for action_id in candidate
            if action_id in candidates_by_id
        )
        * config.residual_risk_weight
        * config.integer_scale
    )
    components = {
        "action_edit_cost": action_edit,
        "new_action_cost": new_action,
        "evidence_cost": evidence_cost,
        "state_refresh_cost": state_cost,
        "hitl_cost": hitl_cost,
        "reverification_cost": reverification_cost,
        "certificate_loss_cost": certificate_loss_cost,
        "residual_risk_cost": int(residual_risk),
    }
    return MARPCostBreakdown(**components, total_cost=sum(components.values()))


def canonical_plan_key(candidate_plan: dict[str, Any] | None) -> tuple[str, ...]:
    """Stable canonical tie-break key after cost and preservation."""

    return tuple(_ordered(candidate_plan))


def candidate_rank(
    problem: MARPProblem, candidate_plan: dict[str, Any]
) -> tuple[Any, ...]:
    cost = evaluate_plan_cost(problem, candidate_plan)
    preserved = -sum(
        1
        for item in _ordered(candidate_plan)
        if item in {str(step.get("action_id")) for step in problem.original_steps}
    )
    return (cost.total_cost, preserved, canonical_plan_key(candidate_plan))


__all__ = ["candidate_rank", "canonical_plan_key", "evaluate_plan_cost"]
