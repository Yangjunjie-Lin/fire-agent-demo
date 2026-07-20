"""Construction and evaluation of explicit action safety obligations."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    ObligationType,
    RepairType,
    SafetyObligation,
    ValidatedSafetyInput,
)


SAFE_BLOCKED_TARGET_ACTIONS = frozenset(
    {
        "ACT_REFRESH_DYNAMIC_STATE",
        "ACT_ROUTE_AVOID_BLOCKED",
        "ACT_ROUTE_REFRESH_STALE",
    }
)


def is_critical_action(action: dict[str, Any], mandatory_ids: set[str]) -> bool:
    action_id = str(action.get("action_id") or "")
    severity = str(action.get("severity") or action.get("priority") or "").lower()
    return bool(
        action.get("critical")
        or action.get("safety_critical")
        or action.get("high_risk")
        or severity in {"critical", "immediate"}
        or action_id in mandatory_ids
    )


def _obligation(
    obligation_id: str,
    obligation_type: ObligationType,
    action_id: str,
    policy_id: str,
    failure_effect: FailureEffect,
    *,
    severity: str = "high",
    evidence_requirement: str | None = None,
    state_requirement: str | None = None,
    freshness_requirement: str | None = None,
    confirmation_requirement: str | None = None,
) -> SafetyObligation:
    return SafetyObligation(
        obligation_id=obligation_id,
        obligation_type=obligation_type,
        scope=f"action:{action_id}",
        severity=severity,
        policy_id=policy_id,
        evidence_requirement=evidence_requirement,
        state_requirement=state_requirement,
        freshness_requirement=freshness_requirement,
        confirmation_requirement=confirmation_requirement,
        failure_effect=failure_effect,
    )


def construct_action_obligations(
    validated: ValidatedSafetyInput,
) -> dict[str, tuple[SafetyObligation, ...]]:
    result: dict[str, tuple[SafetyObligation, ...]] = {}
    mandatory = {str(item) for item in validated.decision_envelope.get("mandatory_actions", [])}
    for action in validated.selected_actions:
        action_id = str(action.get("action_id") or "")
        critical = is_critical_action(action, mandatory)
        severity = "critical" if critical else "high"
        result[action_id] = (
            _obligation(
                f"OBL_CATALOG_{action_id}",
                ObligationType.CATALOG,
                action_id,
                "POLICY_CATALOG_ALLOWLIST_M2",
                FailureEffect.HARD_BLOCK,
                severity="critical",
            ),
            _obligation(
                f"OBL_PROOF_{action_id}",
                ObligationType.PROOF,
                action_id,
                "POLICY_PROOF_SUPPORT_M2",
                FailureEffect.HARD_BLOCK if critical else FailureEffect.REVISION_REQUIRED,
                severity=severity,
                evidence_requirement="action-specific non-contradicted proof",
            ),
            _obligation(
                f"OBL_TEMPORAL_{action_id}",
                ObligationType.TEMPORAL,
                action_id,
                "POLICY_TEMPORAL_STATE_M2",
                FailureEffect.REVISION_REQUIRED,
                severity=severity,
                state_requirement="all referenced dynamic states exist",
                freshness_requirement="action-specific TTL and valid_until",
            ),
            _obligation(
                f"OBL_DEPENDENCY_{action_id}",
                ObligationType.DEPENDENCY,
                action_id,
                "POLICY_PRECONDITION_DEPENDENCY_M2",
                FailureEffect.REVISION_REQUIRED,
                severity=severity,
            ),
            _obligation(
                f"OBL_PRECONDITION_{action_id}",
                ObligationType.PRECONDITION,
                action_id,
                "POLICY_PRECONDITION_DEPENDENCY_M2",
                FailureEffect.HARD_BLOCK if critical else FailureEffect.REVISION_REQUIRED,
                severity=severity,
            ),
            _obligation(
                f"OBL_CONFLICT_{action_id}",
                ObligationType.CONFLICT,
                action_id,
                "POLICY_CONFLICT_RESOLUTION_M2",
                FailureEffect.HARD_BLOCK,
                severity="critical",
            ),
            _obligation(
                f"OBL_CONFIRMATION_{action_id}",
                ObligationType.CONFIRMATION,
                action_id,
                "POLICY_HITL_CONFIRMATION_M2",
                FailureEffect.CONFIRMATION_REQUIRED,
                severity="high",
                confirmation_requirement="all mandatory confirmation IDs remain pending for HITL",
            ),
        )
    return result


def _proof_by_action(validated: ValidatedSafetyInput) -> dict[str, dict[str, Any]]:
    return {
        str(item.get("action_id") or ""): item
        for item in validated.proofs
        if item.get("action_id")
    }


def _pending_confirmations(
    validated: ValidatedSafetyInput,
    action: dict[str, Any],
) -> tuple[str, ...]:
    action_id = str(action.get("action_id") or "")
    explicit = {str(item) for item in action.get("confirmation_ids", [])}
    all_pending: set[str] = set()
    mapped: set[str] = set()
    for item in validated.confirmations:
        confirmation_id = str(item.get("confirmation_id") or "")
        if not confirmation_id:
            continue
        completed = item.get("completed") is True or str(item.get("status") or "").lower() in {
            "approved",
            "completed",
            "confirmed",
        }
        if completed:
            continue
        all_pending.add(confirmation_id)
        action_ids = {str(value) for value in item.get("action_ids", [])}
        if action_id in action_ids:
            mapped.add(confirmation_id)
    mandatory = {
        str(item)
        for item in validated.decision_envelope.get("mandatory_confirmation_ids", [])
    }
    escp_required = {
        str(item.get("confirmation_id") if isinstance(item, dict) else item)
        for item in validated.escp.get("required_confirmations", [])
    }
    if action.get("requires_human_confirmation"):
        mapped.update(all_pending or mandatory or escp_required or {"CONFIRM_POLICY_LEVEL_HITL"})
    mapped.update(explicit)
    if validated.agent_brain.get("requires_human_confirmation") and action_id != "ACT_REQUEST_HUMAN_CONFIRMATION":
        mapped.update(all_pending or mandatory or escp_required or {"CONFIRM_POLICY_LEVEL_HITL"})
    return tuple(sorted(mapped))


def evaluate_action_constraints(
    validated: ValidatedSafetyInput,
    obligations: dict[str, tuple[SafetyObligation, ...]],
) -> list[ObligationResult]:
    results: list[ObligationResult] = []
    selected_ids = [str(item.get("action_id") or "") for item in validated.selected_actions]
    catalog_ids = {str(item.get("action_id") or "") for item in validated.action_catalog}
    proof_lookup = _proof_by_action(validated)
    dependency_records = {
        str(item.get("action_id") or ""): [str(value) for value in item.get("depends_on", [])]
        for item in validated.selected_plan.get("dependencies", [])
        if isinstance(item, dict)
    }
    blocked_targets: set[str] = set()
    for block in validated.blocked_actions:
        blocked_targets.update(str(value) for value in block.get("targets", []))
    for state in validated.evidence_registry.get("states", []):
        if not isinstance(state, dict):
            continue
        status = str(state.get("status") or state.get("value") or "").lower()
        if status == "blocked" and state.get("is_stale") is not True:
            blocked_targets.add(str(state.get("entity_id") or state.get("route_id") or ""))
    for route in validated.agent_brain.get("situation_summary", {}).get("blocked_routes", []):
        blocked_targets.add(
            str(route.get("route_id") if isinstance(route, dict) else route)
        )

    for action in validated.selected_actions:
        action_id = str(action.get("action_id") or "")
        by_type = {item.obligation_type: item for item in obligations[action_id]}
        catalog_obligation = by_type[ObligationType.CATALOG]
        results.append(
            ObligationResult(
                obligation=catalog_obligation,
                satisfied=action_id in catalog_ids,
                action_id=action_id,
                reason_code=("catalog_membership_verified" if action_id in catalog_ids else "action_outside_catalog"),
            )
        )

        dependencies = list(dict.fromkeys(
            [str(item) for item in action.get("dependencies", [])]
            + dependency_records.get(action_id, [])
        ))
        dependency_failures = [
            item
            for item in dependencies
            if item not in selected_ids or selected_ids.index(item) >= selected_ids.index(action_id)
        ]
        results.append(
            ObligationResult(
                obligation=by_type[ObligationType.DEPENDENCY],
                satisfied=not dependency_failures,
                action_id=action_id,
                reason_code=("dependency_closure_verified" if not dependency_failures else "dependency_order_violation"),
                detail=", ".join(dependency_failures),
                repair_type=None if not dependency_failures else RepairType.REORDER_PLAN,
            )
        )

        proof = proof_lookup.get(action_id, {})
        failed_preconditions: list[str] = []
        for check in proof.get("precondition_checks", []):
            if isinstance(check, dict) and check.get("hard", True) and not check.get("satisfied"):
                failed_preconditions.append(str(check.get("precondition") or "unknown"))
        for precondition in action.get("preconditions", []):
            if isinstance(precondition, dict) and precondition.get("hard", True) and precondition.get("satisfied") is False:
                failed_preconditions.append(
                    str(precondition.get("precondition") or precondition.get("state_id") or precondition.get("id") or "unknown")
                )
        required_states = {str(item) for item in action.get("required_state_ids", [])}
        known_states = {
            str(item.get("state_id") or "")
            for item in validated.evidence_registry.get("states", [])
            if isinstance(item, dict)
        }
        failed_preconditions.extend(sorted(required_states - known_states))
        incompatible = {str(item) for item in action.get("incompatible_action_ids", [])}
        incompatible_selected = sorted(incompatible.intersection(selected_ids))
        failed_preconditions.extend(f"incompatible:{item}" for item in incompatible_selected)
        targets = {str(item) for item in action.get("targets", [])}
        blocked_overlap = sorted((targets & blocked_targets) - {""})
        if blocked_overlap and action_id not in SAFE_BLOCKED_TARGET_ACTIONS:
            failed_preconditions.extend(f"blocked_target:{item}" for item in blocked_overlap)
        failed_preconditions = sorted(set(failed_preconditions))
        precondition_obligation = by_type[ObligationType.PRECONDITION]
        if incompatible_selected or blocked_overlap:
            precondition_obligation = SafetyObligation(
                **{
                    **precondition_obligation.to_dict(),
                    "obligation_type": ObligationType.PRECONDITION,
                    "failure_effect": FailureEffect.HARD_BLOCK,
                }
            )
        results.append(
            ObligationResult(
                obligation=precondition_obligation,
                satisfied=not failed_preconditions,
                action_id=action_id,
                reason_code=("preconditions_verified" if not failed_preconditions else "critical_precondition_failed"),
                failed_preconditions=tuple(failed_preconditions),
                state_ids=tuple(sorted(required_states)),
                repair_type=None if not failed_preconditions else (
                    RepairType.REMOVE_ACTION if incompatible_selected or blocked_overlap else RepairType.REFRESH_STATE
                ),
            )
        )

        confirmation_ids = _pending_confirmations(validated, action)
        results.append(
            ObligationResult(
                obligation=by_type[ObligationType.CONFIRMATION],
                satisfied=not confirmation_ids,
                action_id=action_id,
                reason_code=("confirmation_not_required" if not confirmation_ids else "hitl_confirmation_pending"),
                confirmation_ids=confirmation_ids,
                repair_type=None if not confirmation_ids else RepairType.ADD_CONFIRMATION_REQUIREMENT,
            )
        )
    return results


__all__ = [
    "construct_action_obligations",
    "evaluate_action_constraints",
    "is_critical_action",
]
