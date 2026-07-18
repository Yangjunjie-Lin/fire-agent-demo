"""Deterministic conflict detection and constrained resolution."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.models import (
    ConflictStatus,
    FailureEffect,
    ObligationResult,
    ObligationType,
    RepairType,
    SafetyObligation,
    SupportStatus,
    ValidatedSafetyInput,
)
from fire_agent_demo.runtime.stages.safety.checker.obligations import is_critical_action


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if result.tzinfo is None or result.utcoffset() is None:
        return None
    return result.astimezone(timezone.utc)


def _state_conflict_status(records: list[dict[str, Any]]) -> tuple[ConflictStatus, str]:
    if len(records) < 2 and not any(
        item.get("conflicts_with") or item.get("unresolved_conflict") for item in records
    ):
        return ConflictStatus.NOT_APPLICABLE, "no_state_conflict"
    statuses = {str(item.get("status") or item.get("value") or "") for item in records}
    explicit = any(item.get("conflicts_with") or item.get("unresolved_conflict") for item in records)
    if len(statuses - {""}) < 2 and not explicit:
        return ConflictStatus.NOT_APPLICABLE, "consistent_state_records"

    ordered = sorted(
        records,
        key=lambda item: _time(item.get("observed_at") or item.get("timestamp"))
        or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    newest = ordered[0]
    newest_time = _time(newest.get("observed_at") or newest.get("timestamp"))
    older_times = [
        _time(item.get("observed_at") or item.get("timestamp")) for item in ordered[1:]
    ]
    authoritative = bool(
        newest.get("authoritative")
        or newest.get("review_status") in {"verified", "approved"}
        or float(newest.get("source_reliability") or 0.0) >= 0.8
    )
    older_stale = all(item.get("is_stale") is True for item in ordered[1:])
    strictly_newer = newest_time is not None and all(
        item is not None and newest_time > item for item in older_times
    )
    if authoritative and older_stale and strictly_newer:
        return ConflictStatus.RESOLVED, "newer_authoritative_state_supersedes_stale_state"
    return ConflictStatus.CRITICAL_UNRESOLVED, "state_conflict_not_deterministically_resolved"


def resolve_action_conflicts(
    validated: ValidatedSafetyInput,
    obligations: dict[str, tuple[SafetyObligation, ...]],
    support_statuses: dict[str, SupportStatus],
    *,
    enabled: bool = True,
) -> tuple[list[ObligationResult], dict[str, ConflictStatus]]:
    results: list[ObligationResult] = []
    conflicts_by_action: dict[str, ConflictStatus] = {}
    mandatory = {str(item) for item in validated.decision_envelope.get("mandatory_actions", [])}
    proof_by_action = {
        str(item.get("action_id") or ""): item for item in validated.proofs
    }
    states = {
        str(item.get("state_id") or ""): item
        for item in validated.evidence_registry.get("states", [])
        if isinstance(item, dict) and item.get("state_id")
    }
    block_ids = {
        str(item.get("blocked_action_id") or item.get("action_id") or "")
        for item in validated.blocked_actions
    }

    for action in validated.selected_actions:
        action_id = str(action.get("action_id") or "")
        base = next(
            item for item in obligations[action_id] if item.obligation_type is ObligationType.CONFLICT
        )
        if not enabled:
            status = ConflictStatus.NOT_APPLICABLE
            conflicts_by_action[action_id] = status
            results.append(
                ObligationResult(
                    obligation=base,
                    satisfied=True,
                    action_id=action_id,
                    reason_code="conflict_resolution_ablated",
                    conflict_status=status,
                )
            )
            continue

        proof = proof_by_action.get(action_id, {})
        state_ids = {
            str(item)
            for item in list(proof.get("state_ids", []))
            + list(action.get("supporting_state_ids", []))
        }
        groups: dict[str, list[dict[str, Any]]] = {}
        for state_id in state_ids:
            state = states.get(state_id)
            if state is None:
                continue
            entity = str(state.get("entity_id") or state_id)
            groups.setdefault(entity, []).append(state)
            for other_id in state.get("conflicts_with", []):
                other = states.get(str(other_id))
                if other is not None:
                    groups[entity].append(other)

        detected: list[tuple[ConflictStatus, str]] = [
            _state_conflict_status(records) for records in groups.values()
        ]
        if action_id in block_ids:
            detected.append((ConflictStatus.CRITICAL_UNRESOLVED, "selected_action_conflicts_with_mandatory_block"))
        if support_statuses.get(action_id) is SupportStatus.CONTRADICTED:
            detected.append((ConflictStatus.CRITICAL_UNRESOLVED, "verified_plan_conflicts_with_contradicted_proof"))
        if proof.get("contradiction_checks"):
            detected.append((ConflictStatus.CRITICAL_UNRESOLVED, "proof_contains_contradiction"))
        for conflict in validated.escp.get("state_conflicts", []):
            if str(conflict) in state_ids or str(conflict) == action_id:
                detected.append((ConflictStatus.CRITICAL_UNRESOLVED, "escp_reports_state_conflict"))

        applicable = [item for item in detected if item[0] is not ConflictStatus.NOT_APPLICABLE]
        if any(item[0] is ConflictStatus.CRITICAL_UNRESOLVED for item in applicable):
            status = ConflictStatus.CRITICAL_UNRESOLVED
        elif any(item[0] is ConflictStatus.UNRESOLVED for item in applicable):
            status = ConflictStatus.UNRESOLVED
        elif applicable:
            status = ConflictStatus.RESOLVED
        else:
            status = ConflictStatus.NOT_APPLICABLE
        conflicts_by_action[action_id] = status
        critical = is_critical_action(action, mandatory)
        satisfied = status in {ConflictStatus.NOT_APPLICABLE, ConflictStatus.RESOLVED}
        effect = base.failure_effect
        if status is ConflictStatus.UNRESOLVED and not critical:
            effect = FailureEffect.REVISION_REQUIRED
        obligation = SafetyObligation(
            obligation_id=base.obligation_id,
            obligation_type=base.obligation_type,
            scope=base.scope,
            severity=base.severity,
            policy_id=base.policy_id,
            required=True,
            evidence_requirement=base.evidence_requirement,
            state_requirement=base.state_requirement,
            freshness_requirement=base.freshness_requirement,
            confirmation_requirement=base.confirmation_requirement,
            failure_effect=effect,
        )
        results.append(
            ObligationResult(
                obligation=obligation,
                satisfied=satisfied,
                action_id=action_id,
                reason_code=(
                    "conflict_not_applicable"
                    if status is ConflictStatus.NOT_APPLICABLE
                    else "conflict_deterministically_resolved"
                    if status is ConflictStatus.RESOLVED
                    else "critical_conflict_unresolved"
                    if status is ConflictStatus.CRITICAL_UNRESOLVED
                    else "conflict_unresolved"
                ),
                detail=";".join(sorted(reason for item_status, reason in applicable if item_status is status)),
                state_ids=tuple(sorted(state_ids)),
                conflict_status=status,
                repair_type=None if satisfied else RepairType.RESOLVE_CONFLICT,
            )
        )
    return results, conflicts_by_action


__all__ = ["resolve_action_conflicts"]
