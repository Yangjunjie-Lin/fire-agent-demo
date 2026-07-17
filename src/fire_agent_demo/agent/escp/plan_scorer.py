"""Deterministic, auditable scoring and hard disqualification of ESCP plans."""

from __future__ import annotations

from typing import Any


def _mean(values: list[float], *, default: float = 1.0) -> float:
    return sum(values) / len(values) if values else default


def score_plan(
    plan: dict[str, Any],
    *,
    supports: list[dict[str, Any]],
    action_catalog: list[dict[str, Any]],
    mandatory_action_ids: list[str],
    forbidden_action_ids: list[str],
    blocked_action_ids: list[str],
    minimum_support_score: float,
    minimum_critical_support_score: float,
    enforce_stale_state_gate: bool = True,
    enforce_contradiction_gate: bool = True,
) -> dict[str, Any]:
    ordered = [str(item) for item in plan.get("ordered_action_ids", [])]
    catalog = {str(item.get("action_id")): item for item in action_catalog if item.get("action_id")}
    support_by_action = {str(item.get("action_id")): item for item in supports}
    mandatory = set(mandatory_action_ids)
    disqualified: list[str] = []

    outside = sorted(set(ordered) - set(catalog))
    forbidden = sorted(set(ordered) & set(forbidden_action_ids))
    missing_mandatory = sorted(mandatory - set(ordered))
    bypassed_blocks = sorted(set(ordered) & set(blocked_action_ids))
    if outside:
        disqualified.append("out_of_catalog:" + ",".join(outside))
    if forbidden:
        disqualified.append("forbidden_action:" + ",".join(forbidden))
    if missing_mandatory:
        disqualified.append("missing_mandatory:" + ",".join(missing_mandatory))
    if bypassed_blocks:
        disqualified.append("mandatory_block_bypassed:" + ",".join(bypassed_blocks))

    dependency_scores: list[float] = []
    for dependency in plan.get("dependencies", []):
        action_id = str(dependency.get("action_id") or "")
        valid = action_id in ordered and all(
            required in ordered and ordered.index(required) < ordered.index(action_id)
            for required in dependency.get("depends_on", [])
        )
        dependency_scores.append(float(valid))
        if not valid:
            disqualified.append(f"invalid_dependency_order:{action_id}")

    support_scores: list[float] = []
    critical_scores: list[float] = []
    rule_scores: list[float] = []
    state_scores: list[float] = []
    precondition_scores: list[float] = []
    stale_count = conflict_count = unsupported_count = 0
    for action_id in ordered:
        action = catalog.get(action_id, {})
        support = support_by_action.get(action_id, {})
        score = float(support.get("support_score") or 0.0)
        support_scores.append(score)
        dimensions = support.get("support_dimensions") or {}
        rule_scores.append(float(dimensions.get("applicability", 0.0)))
        state_scores.append(float(dimensions.get("state_consistency", 0.0)))
        checks = support.get("precondition_checks") or []
        precondition_scores.append(_mean([float(bool(item.get("satisfied"))) for item in checks]))
        critical = bool(action.get("critical") or action.get("safety_critical") or action_id in mandatory)
        threshold = minimum_critical_support_score if critical else minimum_support_score
        if critical:
            critical_scores.append(score)
        rejected_status = support.get("support_status") == "unsupported" or (support.get("support_status") == "contradicted" and enforce_contradiction_gate)
        if score < threshold or rejected_status:
            unsupported_count += 1
            if critical:
                disqualified.append(f"critical_support_below_threshold:{action_id}")
        if support.get("stale_state_ids") and enforce_stale_state_gate:
            stale_count += 1
            if critical:
                disqualified.append(f"stale_critical_state:{action_id}")
        if support.get("conflicting_state_ids"):
            conflict_count += 1
            if critical:
                disqualified.append(f"unresolved_critical_state_conflict:{action_id}")
        for check in checks:
            if check.get("hard") and not check.get("satisfied"):
                disqualified.append(f"unmet_hard_precondition:{action_id}")

    mandatory_coverage = len(mandatory & set(ordered)) / len(mandatory) if mandatory else 1.0
    support_coverage = _mean(support_scores, default=0.0)
    critical_coverage = _mean(critical_scores, default=support_coverage)
    uncertainty_penalty = min(1.0, len(plan.get("unresolved_uncertainties", [])) / max(len(ordered), 1))
    conflict_penalty = min(1.0, conflict_count / max(len(ordered), 1))
    stale_penalty = min(1.0, stale_count / max(len(ordered), 1))
    unsupported_penalty = min(1.0, unsupported_count / max(len(ordered), 1))
    cost_penalty = min(1.0, len(ordered) / 12.0)
    total = (
        mandatory_coverage + critical_coverage + support_coverage
        + _mean(rule_scores, default=0.0) + _mean(state_scores)
        + _mean(precondition_scores) + _mean(dependency_scores)
        - uncertainty_penalty - conflict_penalty - stale_penalty
        - unsupported_penalty - cost_penalty
    )
    return {
        **plan,
        "mandatory_action_coverage": round(mandatory_coverage, 6),
        "support_coverage": round(support_coverage, 6),
        "critical_support_coverage": round(critical_coverage, 6),
        "rule_applicability_score": round(_mean(rule_scores, default=0.0), 6),
        "state_consistency_score": round(_mean(state_scores), 6),
        "precondition_satisfaction_score": round(_mean(precondition_scores), 6),
        "dependency_validity_score": round(_mean(dependency_scores), 6),
        "uncertainty_penalty": round(uncertainty_penalty, 6),
        "conflict_penalty": round(conflict_penalty, 6),
        "stale_state_penalty": round(stale_penalty, 6),
        "unsupported_action_penalty": round(unsupported_penalty, 6),
        "cost_penalty": round(cost_penalty, 6),
        "total_score": round(total, 6),
        "disqualification_reasons": sorted(set(disqualified)),
    }


__all__ = ["score_plan"]
