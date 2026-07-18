"""Bounded, declarative repair requests routed only to ESCP revision."""

from __future__ import annotations

from collections import defaultdict

from fire_agent_demo.runtime.stages.safety.checker.models import (
    FailureEffect,
    ObligationResult,
    PolicyBundle,
    RepairRequest,
    RepairType,
    ValidatedSafetyInput,
)
from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256


REQUIRED_CHANGES = {
    RepairType.REMOVE_ACTION: "Remove the unsafe selected action from the bounded ESCP plan.",
    RepairType.REPLACE_ACTION_FROM_CATALOG: "Select a supported replacement from the existing action catalog.",
    RepairType.REORDER_PLAN: "Reorder only existing selected actions to satisfy dependency closure.",
    RepairType.REFRESH_STATE: "Refresh the referenced dynamic state and re-run deterministic verification.",
    RepairType.RETRIEVE_EVIDENCE: "Retrieve action-specific evidence and rebuild proof support.",
    RepairType.RESOLVE_CONFLICT: "Resolve the cited conflict using authoritative evidence or state.",
    RepairType.ADD_CONFIRMATION_REQUIREMENT: "Restore the required HITL confirmation obligation.",
    RepairType.REBIND_SUPPORT: "Rebind the action only to registered evidence, rule, and state IDs.",
}

PROHIBITED_CHANGE = (
    "Do not create an action, modify upstream risk/state/evidence, remove a mandatory "
    "control, bypass HITL, or expand the bounded revision budget."
)


def build_repair_requests(
    results: list[ObligationResult],
    validated: ValidatedSafetyInput,
    policy_bundle: PolicyBundle,
    *,
    enabled: bool = True,
) -> tuple[RepairRequest, ...]:
    if not enabled:
        return ()
    grouped: dict[tuple[str, RepairType, str], list[ObligationResult]] = defaultdict(list)
    for item in results:
        if item.satisfied or item.repair_type is None:
            continue
        if item.obligation.failure_effect not in {
            FailureEffect.REVISION_REQUIRED,
            FailureEffect.CONFIRMATION_REQUIRED,
        }:
            continue
        target_action_ids = (
            (item.action_id,)
            if item.action_id is not None
            else tuple(
                str(action.get("action_id") or "")
                for action in validated.selected_actions
                if action.get("action_id")
            )
        )
        for action_id in target_action_ids:
            grouped[(action_id, item.repair_type, item.reason_code)].append(item)

    limit = int(policy_bundle.settings.get("repair_retry_limit", 1))
    used = int(validated.escp.get("revision_count") or 0)
    remaining = max(0, limit - used)
    requests: list[RepairRequest] = []
    for (action_id, repair_type, reason_code), items in sorted(
        grouped.items(), key=lambda entry: entry[0]
    ):
        obligation_ids = tuple(sorted(item.obligation.obligation_id for item in items))
        payload = [action_id, repair_type.value, reason_code, obligation_ids, remaining]
        request_id = "REPAIR_" + canonical_sha256(payload)[:16].upper()
        requests.append(
            RepairRequest(
                repair_request_id=request_id,
                action_id=action_id,
                failed_obligation_ids=obligation_ids,
                repair_type=repair_type,
                required_change=REQUIRED_CHANGES[repair_type],
                prohibited_change=PROHIBITED_CHANGE,
                required_evidence_ids=tuple(
                    sorted({value for item in items for value in item.evidence_ids})
                ),
                required_state_refresh_ids=tuple(
                    sorted({value for item in items for value in item.state_ids})
                ),
                required_confirmation_ids=tuple(
                    sorted({value for item in items for value in item.confirmation_ids})
                ),
                retry_budget_remaining=remaining,
                target_stage="escp_revision",
                reason_code=reason_code,
            )
        )
    return tuple(requests)


__all__ = ["build_repair_requests"]
