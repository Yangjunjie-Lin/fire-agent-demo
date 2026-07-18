"""Bounded execution controller for R0-R5 retrieval policies."""

from __future__ import annotations

import time
from typing import Any, Callable


class RetrievalExecutionController:
    def __init__(self, *, max_retrieval_rounds: int = 2, max_state_refreshes: int = 1) -> None:
        if max_retrieval_rounds < 1 or max_state_refreshes < 0:
            raise ValueError("invalid adaptive retrieval bounds")
        self.max_retrieval_rounds = max_retrieval_rounds
        self.max_state_refreshes = max_state_refreshes

    def execute(
        self,
        *,
        initial_policy: dict[str, Any],
        initial_registry: dict[str, Any],
        retrieve: Callable[[str, list[str], list[str]], dict[str, Any]],
        replan: Callable[[dict[str, Any]], dict[str, Any]],
        refresh_state: Callable[[], dict[str, Any]] | None = None,
        disabled: bool = False,
    ) -> dict[str, Any]:
        if disabled:
            return {"registry": initial_registry, "plan_result": None, "rounds": [], "stopped_reason": "adaptive_retrieval_disabled", "fail_closed": False}
        registry = initial_registry
        rounds = []
        state_refreshes = 0
        previous_ids = set(map(str, registry.get("evidence_ids", [])))
        plan_result = None
        level = str(initial_policy.get("retrieval_level") or "R1")
        for round_number in range(1, self.max_retrieval_rounds + 1):
            started = time.perf_counter()
            missing = [str(item.get("topic") or item) for item in initial_policy.get("missing_topics", [])]
            conflicts = [str(item) for item in initial_policy.get("conflict_ids", [])]
            if level == "R4":
                if refresh_state is not None and state_refreshes < self.max_state_refreshes:
                    update = refresh_state()
                    state_refreshes += 1
                    method = "temporal_state_refresh"
                else:
                    update = {
                        "retrieval_level": "R4", "evidence_registry": registry,
                        "executed_components": [], "disabled_components": ["state_backend", "observation_materialization", "state_reconciliation"],
                        "component_trace": [
                            {"component": component, "call_count": 0, "status": "disabled"}
                            for component in ("state_backend", "observation_materialization", "state_reconciliation")
                        ],
                        "cost": {"retrieval_calls": 0, "state_refresh_calls": 0},
                        "degraded_mode": True, "degradation_reasons": ["state_refresh_disabled"],
                    }
                    method = "state_refresh_disabled"
            else:
                update = retrieve(level, missing, conflicts)
                method = str(update.get("retriever_type") or level)
            updated_registry = update.get("evidence_registry") if isinstance(update.get("evidence_registry"), dict) else registry
            current_ids = set(map(str, updated_registry.get("evidence_ids", [])))
            new_ids = sorted(current_ids - previous_ids)
            removed_ids = sorted(previous_ids - current_ids)
            plan_result = replan(updated_registry)
            r0_insufficient = level == "R0" and not bool(
                (update.get("retrieval_results") or {}).get("rule_support_sufficient")
            )
            if r0_insufficient:
                verification = dict(plan_result.get("verification_result") or {})
                verification.update({
                    "plan_valid": False,
                    "requires_human_confirmation": True,
                    "verifier_decision": "escalate_retrieval",
                    "r0_rule_support_insufficient": True,
                })
                plan_result = {**plan_result, "verification_result": verification}
            retrieval_results = update.get("retrieval_results") or {}
            conflict_status = str(
                retrieval_results.get("conflict_resolution_status") or ""
            )
            unresolved_conflict = bool(
                conflict_status.startswith("unresolved_")
                and (
                    retrieval_results.get("requires_human_confirmation") is True
                    or retrieval_results.get("plan_valid") is False
                )
            )
            if unresolved_conflict:
                verification = dict(plan_result.get("verification_result") or {})
                verification.update({
                    "plan_valid": False,
                    "requires_human_confirmation": True,
                    "verifier_decision": "require_human_confirmation",
                    "unresolved_critical_conflict": True,
                })
                plan_result = {**plan_result, "verification_result": verification}
            before = len(previous_ids)
            after = len(current_ids)
            rounds.append({
                "round": round_number, "reason": initial_policy.get("reason"),
                "missing_topics": missing, "conflict_ids": conflicts,
                "retrieval_method": method, "new_evidence_ids": new_ids,
                "removed_evidence_ids": removed_ids,
                "evidence_sufficiency_delta": after - before,
                "cost": {
                    "retrieval_calls": int((update.get("cost") or {}).get("retrieval_calls") or 0),
                    "state_refreshes": state_refreshes,
                },
                "latency_ms": round((time.perf_counter() - started) * 1000.0, 3),
                "plan_valid": bool((plan_result.get("verification_result") or {}).get("plan_valid")),
                "level_execution": {
                    key: update.get(key) for key in (
                        "retrieval_level", "executed_components", "disabled_components",
                        "component_trace", "state_refresh_results", "conflict_delta",
                        "index_fingerprints", "degraded_mode", "degradation_reasons",
                    )
                },
                "unresolved_critical_conflict": unresolved_conflict,
                "conflict_resolution_status": conflict_status or None,
                "r0_rule_support_insufficient": r0_insufficient,
            })
            registry = updated_registry
            if rounds[-1]["plan_valid"]:
                return {"registry": registry, "plan_result": plan_result, "rounds": rounds, "stopped_reason": "verified_plan", "fail_closed": False}
            if not new_ids and round_number > 1:
                break
            previous_ids = current_ids
            if r0_insufficient:
                level = "R1"
            if (plan_result.get("retrieval_policy") or {}).get("retrieval_level") == "R5":
                level = "R5"
        return {"registry": registry, "plan_result": plan_result, "rounds": rounds, "stopped_reason": "no_improvement_or_round_limit", "fail_closed": True}


__all__ = ["RetrievalExecutionController"]
