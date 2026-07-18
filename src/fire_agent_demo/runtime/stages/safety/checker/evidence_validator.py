"""Deterministic proof and evidence validation without score averaging."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    ObligationType,
    PolicyBundle,
    RepairType,
    SafetyObligation,
    SupportStatus,
    ValidatedSafetyInput,
)
from fire_agent_demo.runtime.stages.safety.checker.obligations import is_critical_action


def _as_ids(*values: Any) -> tuple[str, ...]:
    result: set[str] = set()
    for value in values:
        if isinstance(value, list):
            result.update(str(item) for item in value if item is not None)
    return tuple(sorted(result))


def _record_contradicts(record: dict[str, Any], action_id: str) -> bool:
    stack: list[Any] = [record]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            for key, value in item.items():
                normalized = str(key).lower()
                if normalized in {"stance", "entailment_status", "conflict_status"} and str(value).lower() in {
                    "contradicted",
                    "contradicts",
                    "conflict",
                    "unresolved",
                }:
                    return True
                if normalized in {"contradicts", "contradicted_action_ids"}:
                    values = value if isinstance(value, list) else [value]
                    if action_id in {str(nested) for nested in values}:
                        return True
                stack.append(value)
        elif isinstance(item, list):
            stack.extend(item)
    return False


def _records_by_id(
    registry: dict[str, Any],
    key: str,
    id_keys: tuple[str, ...],
) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for item in registry.get(key, []):
        if not isinstance(item, dict):
            continue
        for id_key in id_keys:
            if item.get(id_key):
                lookup[str(item[id_key])] = item
    return lookup


def validate_action_evidence(
    validated: ValidatedSafetyInput,
    obligations: dict[str, tuple[SafetyObligation, ...]],
    policy_bundle: PolicyBundle,
    *,
    enabled: bool = True,
) -> tuple[list[ObligationResult], dict[str, SupportStatus]]:
    results: list[ObligationResult] = []
    statuses: dict[str, SupportStatus] = {}
    mandatory = {str(item) for item in validated.decision_envelope.get("mandatory_actions", [])}
    proof_by_action = {
        str(item.get("action_id") or ""): item for item in validated.proofs
    }
    rule_lookup = _records_by_id(validated.evidence_registry, "rules", ("rule_id", "id"))
    evidence_lookup = _records_by_id(
        validated.evidence_registry,
        "evidence",
        ("evidence_id", "chunk_id", "source_id", "id"),
    )
    state_lookup = _records_by_id(validated.evidence_registry, "states", ("state_id", "id"))

    for action in validated.selected_actions:
        action_id = str(action.get("action_id") or "")
        base_obligation = next(
            item for item in obligations[action_id] if item.obligation_type is ObligationType.PROOF
        )
        proof = proof_by_action.get(action_id)
        if not enabled:
            statuses[action_id] = SupportStatus.VERIFIED
            results.append(
                ObligationResult(
                    obligation=base_obligation,
                    satisfied=True,
                    action_id=action_id,
                    reason_code="proof_validation_ablated",
                )
            )
            continue

        raw_status = str((proof or {}).get("support_status") or "missing")
        try:
            status = SupportStatus(raw_status)
        except ValueError:
            status = SupportStatus.MISSING
        statuses[action_id] = status
        critical = is_critical_action(action, mandatory)
        rule_ids = _as_ids((proof or {}).get("rule_ids"), action.get("supporting_rule_ids"))
        evidence_ids = _as_ids(
            (proof or {}).get("evidence_chunk_ids"),
            (proof or {}).get("evidence_ids"),
            action.get("supporting_evidence_chunk_ids"),
        )
        state_ids = _as_ids((proof or {}).get("state_ids"), action.get("supporting_state_ids"))
        unknown = (
            set(rule_ids) - set(rule_lookup),
            set(evidence_ids) - set(evidence_lookup),
            set(state_ids) - set(state_lookup),
        )
        unknown_ids = sorted(set().union(*unknown))
        contradicted_records = any(
            _record_contradicts(record, action_id)
            for record in (
                [rule_lookup[item] for item in rule_ids if item in rule_lookup]
                + [evidence_lookup[item] for item in evidence_ids if item in evidence_lookup]
                + [state_lookup[item] for item in state_ids if item in state_lookup]
            )
        )
        verification_errors = tuple(
            sorted(str(item) for item in (proof or {}).get("verification_errors", []))
        )

        satisfied = status is SupportStatus.VERIFIED
        effect = base_obligation.failure_effect
        reason_code = "proof_support_verified"
        repair_type: RepairType | None = None
        if proof is None or status is SupportStatus.MISSING:
            satisfied = False
            effect = FailureEffect.FAIL_CLOSED if critical else FailureEffect.REVISION_REQUIRED
            reason_code = "proof_missing"
            repair_type = RepairType.REBIND_SUPPORT
        elif unknown_ids:
            satisfied = False
            effect = FailureEffect.FAIL_CLOSED if critical else FailureEffect.REVISION_REQUIRED
            reason_code = "proof_references_unknown_support"
            repair_type = RepairType.REBIND_SUPPORT
        elif status is SupportStatus.CONTRADICTED or contradicted_records:
            satisfied = False
            effect = FailureEffect.HARD_BLOCK if critical else FailureEffect.REVISION_REQUIRED
            reason_code = "proof_or_evidence_contradicted"
            repair_type = RepairType.RESOLVE_CONFLICT
        elif status is SupportStatus.UNSUPPORTED:
            satisfied = False
            effect = FailureEffect.HARD_BLOCK if critical else FailureEffect.REVISION_REQUIRED
            reason_code = "proof_unsupported"
            repair_type = RepairType.RETRIEVE_EVIDENCE
        elif status is SupportStatus.PARTIAL:
            satisfied = False
            if critical:
                effect = FailureEffect.REVISION_REQUIRED
            else:
                effect = FailureEffect(
                    str(
                        policy_bundle.settings.get(
                            "partial_noncritical_effect",
                            FailureEffect.CONFIRMATION_REQUIRED.value,
                        )
                    )
                )
            reason_code = "proof_partial"
            repair_type = RepairType.RETRIEVE_EVIDENCE
        elif status is SupportStatus.STALE:
            satisfied = False
            effect = FailureEffect.REVISION_REQUIRED
            reason_code = "proof_stale"
            repair_type = RepairType.REFRESH_STATE
        elif verification_errors:
            satisfied = False
            effect = FailureEffect.REVISION_REQUIRED
            reason_code = "proof_verification_errors"
            repair_type = RepairType.REBIND_SUPPORT

        obligation = SafetyObligation(
            obligation_id=base_obligation.obligation_id,
            obligation_type=base_obligation.obligation_type,
            scope=base_obligation.scope,
            severity=base_obligation.severity,
            policy_id=base_obligation.policy_id,
            required=True,
            evidence_requirement=base_obligation.evidence_requirement,
            state_requirement=base_obligation.state_requirement,
            freshness_requirement=base_obligation.freshness_requirement,
            confirmation_requirement=base_obligation.confirmation_requirement,
            failure_effect=effect,
        )
        results.append(
            ObligationResult(
                obligation=obligation,
                satisfied=satisfied,
                action_id=action_id,
                reason_code=reason_code,
                detail=";".join(unknown_ids + list(verification_errors)),
                rule_ids=rule_ids,
                evidence_ids=evidence_ids,
                state_ids=state_ids,
                repair_type=repair_type,
            )
        )
    return results, statuses


__all__ = ["validate_action_evidence"]
