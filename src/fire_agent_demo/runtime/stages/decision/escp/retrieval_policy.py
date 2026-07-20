"""Deterministic risk-adaptive retrieval policy R0-R5."""

from __future__ import annotations

from typing import Any


def select_retrieval_level(
    *,
    risk_assessment: dict[str, Any],
    evidence_critic: dict[str, Any] | None = None,
    state_summary: dict[str, Any] | None = None,
    latency_budget_ms: float | None = None,
) -> dict[str, Any]:
    critic, state = evidence_critic or {}, state_summary or {}
    risk = str(risk_assessment.get("risk_level") or "unknown").lower()
    conflict = critic.get("contradiction_status") in {"possible", "confirmed"} or bool(state.get("conflicts"))
    stale = bool(state.get("stale_state_ids")) or bool(state.get("missing_critical_state"))
    insufficient = critic.get("evidence_completeness") in {"partial", "insufficient"} or bool(critic.get("additional_retrieval_required"))
    if conflict:
        level, reason = "R5", "conflict_directed_second_retrieval"
    elif stale and risk in {"high", "critical", "unknown"}:
        level, reason = "R4", "dynamic_state_refresh_required"
    elif risk in {"critical", "high"}:
        level, reason = "R3", "high_risk_graph_and_hierarchical_evidence"
    elif insufficient:
        level, reason = "R2", "evidence_insufficient"
    elif risk in {"medium"}:
        level, reason = "R1", "moderate_risk_sparse_evidence"
    else:
        level, reason = "R0", "rules_sufficient_for_low_risk"
    budget_degraded = latency_budget_ms is not None and latency_budget_ms <= 0
    if budget_degraded and level not in {"R4", "R5"}:
        level, reason = "R1", "budget_degraded_but_safety_rules_and_sparse_preserved"
    return {"retrieval_level": level, "reason": reason, "llm_controlled": False, "budget_degraded": budget_degraded, "safety_critical_retrieval_skippable": False}
