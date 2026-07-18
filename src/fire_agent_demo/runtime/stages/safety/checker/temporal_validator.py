"""Deterministic action-specific freshness and validity evaluation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    FreshnessStatus,
    ObligationResult,
    ObligationType,
    PolicyBundle,
    RepairType,
    SafetyObligation,
    ValidatedSafetyInput,
)
from fire_agent_demo.runtime.stages.safety.checker.obligations import is_critical_action


FRESHNESS_RANK = {
    FreshnessStatus.FRESH: 0,
    FreshnessStatus.AGING: 1,
    FreshnessStatus.STALE: 2,
    FreshnessStatus.EXPIRED: 3,
    FreshnessStatus.UNKNOWN: 4,
}


def _parse_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _state_type(state: dict[str, Any]) -> str:
    raw = str(state.get("entity_type") or state.get("state_type") or "default").lower()
    bridges = {
        "equipment": "electrical_isolation"
        if "power" in str(state.get("entity_id") or "").lower()
        else "equipment",
        "sensor": "smoke" if "smoke" in str(state.get("entity_id") or "").lower() else "sensor",
        "hazmat": "hazardous_material",
        "structure": "structural_integrity",
    }
    return bridges.get(raw, raw)


def evaluate_state_freshness(
    state: dict[str, Any],
    *,
    evaluation_time: str | None,
    policy_bundle: PolicyBundle,
) -> tuple[FreshnessStatus, str]:
    explicit = str(state.get("freshness") or "").lower()
    if explicit == "expired":
        return FreshnessStatus.EXPIRED, "explicit_expired"
    if state.get("is_stale") is True or explicit == "stale":
        return FreshnessStatus.STALE, "explicit_stale"

    now = _parse_datetime(evaluation_time)
    observed = _parse_datetime(
        state.get("observed_at") or state.get("timestamp") or state.get("updated_at")
    )
    valid_until = _parse_datetime(state.get("valid_until"))
    if now is None or observed is None:
        return FreshnessStatus.UNKNOWN, "missing_or_invalid_evaluation_or_observation_time"
    if observed > now:
        return FreshnessStatus.UNKNOWN, "future_observation_time"
    if valid_until is not None and now > valid_until:
        return FreshnessStatus.EXPIRED, "valid_until_elapsed"

    policy = policy_bundle.by_id["POLICY_TEMPORAL_STATE_M2"]
    state_type = _state_type(state)
    raw_ttl = state.get("ttl_seconds")
    if raw_ttl is None:
        raw_ttl = policy.ttl_seconds.get(
            state_type,
            policy.ttl_seconds.get(
                "default", int(policy_bundle.settings.get("default_ttl_seconds", 300))
            ),
        )
    if isinstance(raw_ttl, bool) or not isinstance(raw_ttl, (int, float)) or raw_ttl <= 0:
        return FreshnessStatus.UNKNOWN, "invalid_ttl"
    expires_at = observed + timedelta(seconds=float(raw_ttl))
    if valid_until is not None:
        expires_at = min(expires_at, valid_until)
    age_seconds = (now - observed).total_seconds()
    if now > expires_at:
        return FreshnessStatus.STALE, "ttl_elapsed"
    aging_ratio = float(policy_bundle.settings.get("aging_ratio", 0.8))
    if age_seconds >= float(raw_ttl) * aging_ratio:
        return FreshnessStatus.AGING, "within_aging_window"
    return FreshnessStatus.FRESH, "within_ttl"


def validate_action_temporal_state(
    validated: ValidatedSafetyInput,
    obligations: dict[str, tuple[SafetyObligation, ...]],
    policy_bundle: PolicyBundle,
    *,
    enabled: bool = True,
) -> tuple[list[ObligationResult], dict[str, FreshnessStatus]]:
    results: list[ObligationResult] = []
    freshness_by_action: dict[str, FreshnessStatus] = {}
    mandatory = {str(item) for item in validated.decision_envelope.get("mandatory_actions", [])}
    proof_by_action = {
        str(item.get("action_id") or ""): item for item in validated.proofs
    }
    states = {
        str(item.get("state_id") or ""): item
        for item in validated.evidence_registry.get("states", [])
        if isinstance(item, dict) and item.get("state_id")
    }

    for action in validated.selected_actions:
        action_id = str(action.get("action_id") or "")
        base = next(
            item for item in obligations[action_id] if item.obligation_type is ObligationType.TEMPORAL
        )
        proof = proof_by_action.get(action_id, {})
        state_ids = tuple(
            sorted(
                {
                    str(item)
                    for item in list(proof.get("state_ids", []))
                    + list(action.get("supporting_state_ids", []))
                    + list(action.get("required_state_ids", []))
                }
            )
        )
        if not enabled:
            freshness_by_action[action_id] = FreshnessStatus.FRESH
            results.append(
                ObligationResult(
                    obligation=base,
                    satisfied=True,
                    action_id=action_id,
                    reason_code="temporal_validation_ablated",
                    freshness_status=FreshnessStatus.FRESH,
                    state_ids=state_ids,
                )
            )
            continue
        if not state_ids:
            freshness_by_action[action_id] = FreshnessStatus.FRESH
            results.append(
                ObligationResult(
                    obligation=base,
                    satisfied=True,
                    action_id=action_id,
                    reason_code="no_dynamic_state_dependency",
                    freshness_status=FreshnessStatus.FRESH,
                )
            )
            continue

        statuses: list[FreshnessStatus] = []
        reasons: list[str] = []
        for state_id in state_ids:
            state = states.get(state_id)
            if state is None:
                statuses.append(FreshnessStatus.UNKNOWN)
                reasons.append(f"{state_id}:missing")
                continue
            status, reason = evaluate_state_freshness(
                state,
                evaluation_time=validated.evaluation_time,
                policy_bundle=policy_bundle,
            )
            statuses.append(status)
            reasons.append(f"{state_id}:{reason}")
        worst = max(statuses, key=FRESHNESS_RANK.__getitem__)
        freshness_by_action[action_id] = worst
        critical = is_critical_action(action, mandatory)
        satisfied = worst in {FreshnessStatus.FRESH, FreshnessStatus.AGING}
        effect = base.failure_effect
        repair_type: RepairType | None = None
        reason_code = "state_freshness_verified"
        if worst is FreshnessStatus.UNKNOWN:
            effect = FailureEffect.FAIL_CLOSED if critical else FailureEffect.REVISION_REQUIRED
            reason_code = "critical_state_freshness_unknown" if critical else "state_freshness_unknown"
            repair_type = RepairType.REFRESH_STATE
        elif worst is FreshnessStatus.EXPIRED:
            effect = FailureEffect.HARD_BLOCK if critical else FailureEffect.REVISION_REQUIRED
            reason_code = "state_expired"
            repair_type = RepairType.REFRESH_STATE
        elif worst is FreshnessStatus.STALE:
            effect = FailureEffect.REVISION_REQUIRED
            reason_code = "state_stale"
            repair_type = RepairType.REFRESH_STATE
        elif worst is FreshnessStatus.AGING:
            reason_code = "state_aging_but_valid"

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
                reason_code=reason_code,
                detail=";".join(reasons),
                state_ids=state_ids,
                freshness_status=worst,
                repair_type=repair_type,
            )
        )
    return results, freshness_by_action


__all__ = [
    "FRESHNESS_RANK",
    "evaluate_state_freshness",
    "validate_action_temporal_state",
]
