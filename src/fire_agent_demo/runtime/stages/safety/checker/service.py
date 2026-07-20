"""Pure orchestration service for the deterministic Deterministic Safety Assurance."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.assurance import build_assurance_certificate
from fire_agent_demo.runtime.stages.safety.checker.conflict_resolver import resolve_action_conflicts
from fire_agent_demo.runtime.stages.safety.checker.evidence_validator import validate_action_evidence
from fire_agent_demo.runtime.stages.safety.checker.input_validator import validate_safety_input
from fire_agent_demo.runtime.stages.safety.checker.models import (
    ActionSafetyDecision,
    ConflictStatus,
    FailureEffect,
    FreshnessStatus,
    ObligationResult,
    PolicyBundle,
    PolicyDefinition,
    RepairRequest,
    RepairType,
    SafetyDecisionStatus,
    SafetyObligation,
    SupportStatus,
    ValidationIssue,
)
from fire_agent_demo.runtime.stages.safety.checker.obligations import (
    construct_action_obligations,
    evaluate_action_constraints,
    is_critical_action,
)
from fire_agent_demo.runtime.stages.safety.checker.policy import PolicyBundleError, load_policy_bundle
from fire_agent_demo.runtime.stages.safety.checker.precedence import (
    PRECEDENCE_LATTICE,
    aggregate_decision,
    decide_from_obligations,
    highest_failure_effect,
    legacy_status,
)
from fire_agent_demo.runtime.stages.safety.checker.repair import build_repair_requests
from fire_agent_demo.runtime.stages.safety.checker.risk_confidence_validator import (
    evaluate_risk_confidence,
)
from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.safety.checker.temporal_validator import validate_action_temporal_state


SCHEMA_VERSION = "safety-decision-v2"
KNOWN_ABLATIONS = frozenset(
    {
        "action_level_obligations",
        "assurance_certificate",
        "conflict_resolution",
        "policy_precedence",
        "proof_validation",
        "repair_protocol",
        "temporal_validation",
    }
)


def _fallback_policy(reason: str) -> PolicyBundle:
    return PolicyBundle(
        schema_version="safety-policy-bundle-v1",
        bundle_id="SAFETY_POLICY_UNAVAILABLE",
        policy_version="0.0.0",
        generated_at_policy="policy_unavailable_no_wall_clock",
        max_payload_bytes=1_048_576,
        settings={"repair_retry_limit": 0},
        policies=(
            PolicyDefinition(
                policy_id="POLICY_INPUT_AUTHORITY_M2",
                policy_version="0.0.0",
                description="Fallback fail-closed policy only.",
                source_type="deterministic_policy",
                applicable_action_types=("*",),
                failure_effect=FailureEffect.FAIL_CLOSED,
                severity="critical",
            ),
        ),
        sha256=canonical_sha256({"policy_unavailable": reason}),
        source_path="unavailable",
    )


def _issue_result(issue: ValidationIssue) -> ObligationResult:
    repair_type_by_reason = {
        "invalid_escp_plan": RepairType.REORDER_PLAN,
        "missing_or_invalid_selected_plan_id": RepairType.REORDER_PLAN,
        "selected_plan_not_found": RepairType.REORDER_PLAN,
        "selected_plan_action_order_mismatch": RepairType.REORDER_PLAN,
    }
    obligation = SafetyObligation(
        obligation_id=issue.issue_id,
        obligation_type=issue.obligation_type,
        scope=f"action:{issue.action_id}" if issue.action_id else "global",
        severity=issue.severity,
        policy_id=issue.policy_id,
        failure_effect=issue.failure_effect,
    )
    return ObligationResult(
        obligation=obligation,
        satisfied=False,
        reason_code=issue.reason_code,
        detail=issue.detail,
        action_id=issue.action_id,
        repair_type=repair_type_by_reason.get(issue.reason_code),
    )


def _hazard_control_issues(payload: dict[str, Any]) -> list[ValidationIssue]:
    """Preserve stable hazard finding IDs without granting legacy authority."""

    agent = payload.get("agent_brain") if isinstance(payload.get("agent_brain"), dict) else payload
    summary = agent.get("situation_summary") if isinstance(agent.get("situation_summary"), dict) else {}
    candidates = {
        str(item.get("action_id") or "")
        for item in agent.get("candidate_actions", [])
        if isinstance(item, dict)
    }
    blocks = {
        str(item.get("blocked_action_id") or item.get("action_id") or "")
        for item in agent.get("blocked_actions", [])
        if isinstance(item, dict)
    }
    issues: list[ValidationIssue] = []
    if summary.get("fire_type") == "electrical_fire":
        if "ACT_ELECTRICAL_POWER_CHECK" not in candidates:
            issues.append(
                ValidationIssue(
                    issue_id="CHECK_MISSING_ELECTRICAL_POWER_CHECK",
                    reason_code="missing_electrical_power_check",
                    detail="Electrical-fire input omitted the required power isolation check.",
                    failure_effect=FailureEffect.FAIL_CLOSED,
                    policy_id="POLICY_MANDATORY_CONTROL_M2",
                )
            )
        if "BLOCK_UNVERIFIED_WATER_SUPPRESSION" not in blocks:
            issues.append(
                ValidationIssue(
                    issue_id="CHECK_MISSING_WATER_SUPPRESSION_BLOCK",
                    reason_code="missing_water_suppression_block",
                    detail="Electrical-fire input omitted a mandatory suppression block.",
                    failure_effect=FailureEffect.FAIL_CLOSED,
                    policy_id="POLICY_MANDATORY_CONTROL_M2",
                )
            )
    if summary.get("smoke_level") == "high":
        if "ACT_SMOKE_PROTECTION_CHECK" not in candidates:
            issues.append(
                ValidationIssue(
                    issue_id="CHECK_MISSING_SMOKE_PROTECTION_CHECK",
                    reason_code="missing_smoke_protection_check",
                    detail="High-smoke input omitted the required protection check.",
                    failure_effect=FailureEffect.FAIL_CLOSED,
                    policy_id="POLICY_MANDATORY_CONTROL_M2",
                )
            )
        if "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION" not in blocks:
            issues.append(
                ValidationIssue(
                    issue_id="CHECK_MISSING_SMOKE_ENTRY_BLOCK",
                    reason_code="missing_smoke_entry_block",
                    detail="High-smoke input omitted a mandatory entry block.",
                    failure_effect=FailureEffect.FAIL_CLOSED,
                    policy_id="POLICY_MANDATORY_CONTROL_M2",
                )
            )
    return issues


def _result_sort_key(item: ObligationResult) -> tuple[str, str, str]:
    return (
        item.action_id or "",
        item.obligation.obligation_id,
        item.reason_code,
    )


def _unique_results(results: list[ObligationResult]) -> list[ObligationResult]:
    unique: dict[tuple[str, str, str], ObligationResult] = {}
    for item in results:
        unique[_result_sort_key(item)] = item
    return sorted(unique.values(), key=_result_sort_key)


def _required_confirmations(
    results: list[ObligationResult],
    originals: tuple[dict[str, Any], ...],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for item in originals:
        identifier = str(item.get("confirmation_id") or "")
        if identifier:
            by_id[identifier] = deepcopy(item)
    for result in results:
        for confirmation_id in result.confirmation_ids:
            by_id.setdefault(
                confirmation_id,
                {
                    "confirmation_id": confirmation_id,
                    "priority": "high",
                    "question": "Can the authorized operator resolve this safety confirmation?",
                    "reason": result.reason_code,
                    "status": "pending",
                    "source": "safety_checker_m2.obligation",
                },
            )
    return [by_id[key] for key in sorted(by_id)]


def _repair_ids_by_action(
    repair_requests: tuple[RepairRequest, ...],
) -> dict[str, tuple[str, ...]]:
    action_ids = {item.action_id for item in repair_requests}
    return {
        action_id: tuple(
            item.repair_request_id
            for item in repair_requests
            if item.action_id == action_id
        )
        for action_id in action_ids
    }


def _rationale(results: list[ObligationResult]) -> str:
    failed = [item for item in results if not item.satisfied]
    if not failed:
        return "all_obligations_satisfied"
    effect = highest_failure_effect(failed)
    selected = [item for item in failed if item.obligation.failure_effect is effect]
    return sorted(selected, key=_result_sort_key)[0].reason_code


def _action_decisions(
    *,
    selected_actions: tuple[dict[str, Any], ...],
    decision_envelope: dict[str, Any],
    all_results: list[ObligationResult],
    support_statuses: dict[str, SupportStatus],
    freshness_statuses: dict[str, FreshnessStatus],
    conflict_statuses: dict[str, ConflictStatus],
    repair_requests: tuple[RepairRequest, ...],
    enforce_precedence: bool,
) -> tuple[ActionSafetyDecision, ...]:
    selected_ids = {str(item.get("action_id") or "") for item in selected_actions}
    # Plan-level and missing-action failures constrain every selected action.
    # A fail-closed plan must not contain an individually approved decision.
    global_results = [
        item
        for item in all_results
        if item.action_id is None or item.action_id not in selected_ids
    ]
    mandatory = {str(item) for item in decision_envelope.get("mandatory_actions", [])}
    repair_ids = _repair_ids_by_action(repair_requests)
    output: list[ActionSafetyDecision] = []
    for action in selected_actions:
        action_id = str(action.get("action_id") or "")
        relevant = global_results + [item for item in all_results if item.action_id == action_id]
        decision = decide_from_obligations(
            relevant,
            enforce_precedence=enforce_precedence,
        )
        failed = [item for item in relevant if not item.satisfied]
        satisfied_ids = tuple(
            sorted(item.obligation.obligation_id for item in relevant if item.satisfied)
        )
        failed_ids = tuple(sorted(item.obligation.obligation_id for item in failed))
        severity = "critical" if is_critical_action(action, mandatory) else str(
            action.get("severity") or action.get("priority") or "medium"
        ).lower()
        output.append(
            ActionSafetyDecision(
                action_id=action_id,
                decision=decision,
                severity=severity,
                hard_blocked=decision is SafetyDecisionStatus.BLOCKED,
                requires_confirmation=decision is SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION,
                requires_revision=decision is SafetyDecisionStatus.REVISION_REQUIRED,
                policy_ids=tuple(sorted({item.obligation.policy_id for item in relevant})),
                obligation_ids=tuple(sorted({item.obligation.obligation_id for item in relevant})),
                satisfied_obligations=satisfied_ids,
                failed_obligations=failed_ids,
                support_status=support_statuses.get(action_id, SupportStatus.MISSING),
                supporting_rule_ids=tuple(sorted({value for item in relevant for value in item.rule_ids})),
                supporting_evidence_ids=tuple(sorted({value for item in relevant for value in item.evidence_ids})),
                supporting_state_ids=tuple(sorted({value for item in relevant for value in item.state_ids})),
                freshness_status=freshness_statuses.get(action_id, FreshnessStatus.UNKNOWN),
                conflict_status=conflict_statuses.get(action_id, ConflictStatus.NOT_APPLICABLE),
                failed_preconditions=tuple(
                    sorted({value for item in failed for value in item.failed_preconditions})
                ),
                required_confirmation_ids=tuple(
                    sorted({value for item in relevant for value in item.confirmation_ids})
                ),
                repair_request_ids=repair_ids.get(action_id, ()),
                rationale_code=_rationale(relevant),
                real_world_execution_allowed=False,
            )
        )
    # ESCP ordering is authoritative; do not sort action decisions alphabetically.
    assert {item.action_id for item in output}.issubset(selected_ids)
    return tuple(output)


def _blocked_actions(
    originals: tuple[dict[str, Any], ...],
    action_decisions: tuple[ActionSafetyDecision, ...],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for item in originals:
        identifier = str(item.get("blocked_action_id") or item.get("action_id") or "")
        if identifier:
            by_id[identifier] = deepcopy(item)
    for item in action_decisions:
        if item.decision is not SafetyDecisionStatus.BLOCKED:
            continue
        by_id.setdefault(
            item.action_id,
            {
                "blocked_action_id": item.action_id,
                "severity": item.severity,
                "reason_code": item.rationale_code,
                "source": "safety_checker_m2.action_decision",
            },
        )
    return [by_id[key] for key in sorted(by_id)]


def _next_stage(decision: SafetyDecisionStatus) -> str:
    return {
        SafetyDecisionStatus.APPROVED: "deterministic_composer",
        SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION: "human_in_the_loop",
        SafetyDecisionStatus.REVISION_REQUIRED: "escp_revision",
        SafetyDecisionStatus.BLOCKED: "human_in_the_loop",
        SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED: "human_in_the_loop",
    }[decision]


def _runtime_threshold(runtime_config: Any, field: str, default: float) -> float:
    safety = getattr(runtime_config, "safety", None)
    value = getattr(safety, field, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def run_safety_checker(
    payload: dict[str, Any],
    *,
    runtime_config: Any = None,
    evaluation_time: str | datetime | None = None,
    policy_path: str | None = None,
    disabled_components: set[str] | None = None,
) -> dict[str, Any]:
    """Return a deterministic decision without mutating any upstream object."""

    original = deepcopy(payload)
    disabled = set(disabled_components or ())
    unknown_ablations = disabled - KNOWN_ABLATIONS
    evidence_insufficiency_threshold = _runtime_threshold(
        runtime_config, "evidence_insufficiency_threshold", 0.35
    )
    hitl_escalation_threshold = _runtime_threshold(
        runtime_config, "hitl_escalation_threshold", 0.55
    )
    policy_error: str | None = None
    try:
        policy_bundle = load_policy_bundle(policy_path)
    except PolicyBundleError as exc:
        policy_error = str(exc)
        policy_bundle = _fallback_policy(policy_error)

    validation = validate_safety_input(
        original,
        policy_bundle=policy_bundle,
        evaluation_time=evaluation_time,
    )
    issues = list(validation.issues)
    issues.extend(_hazard_control_issues(original))
    if policy_error is not None:
        issues.append(
            ValidationIssue(
                issue_id="INPUT_POLICY_BUNDLE_UNAVAILABLE_GLOBAL",
                reason_code="policy_bundle_unavailable",
                detail=policy_error,
                failure_effect=FailureEffect.FAIL_CLOSED,
                policy_id="POLICY_INPUT_AUTHORITY_M2",
            )
        )
    if unknown_ablations:
        issues.append(
            ValidationIssue(
                issue_id="INPUT_UNKNOWN_ABLATION_GLOBAL",
                reason_code="unknown_ablation_component",
                detail=", ".join(sorted(unknown_ablations)),
                failure_effect=FailureEffect.FAIL_CLOSED,
                policy_id="POLICY_INPUT_AUTHORITY_M2",
            )
        )

    all_results = [_issue_result(item) for item in issues]
    support_statuses: dict[str, SupportStatus] = {}
    freshness_statuses: dict[str, FreshnessStatus] = {}
    conflict_statuses: dict[str, ConflictStatus] = {}
    repair_requests: tuple[RepairRequest, ...] = ()
    selected_actions: tuple[dict[str, Any], ...] = ()
    envelope: dict[str, Any] = {}
    originals_confirmations: tuple[dict[str, Any], ...] = ()
    originals_blocks: tuple[dict[str, Any], ...] = ()

    if validation.value is not None and policy_error is None:
        validated = validation.value
        selected_actions = validated.selected_actions
        envelope = validated.decision_envelope
        originals_confirmations = validated.confirmations
        originals_blocks = validated.blocked_actions
        obligations = construct_action_obligations(validated)
        all_results.extend(
            evaluate_risk_confidence(
                validated,
                evidence_insufficiency_threshold=evidence_insufficiency_threshold,
                hitl_escalation_threshold=hitl_escalation_threshold,
            )
        )
        if "action_level_obligations" not in disabled:
            all_results.extend(evaluate_action_constraints(validated, obligations))
        evidence_results, support_statuses = validate_action_evidence(
            validated,
            obligations,
            policy_bundle,
            enabled="proof_validation" not in disabled,
        )
        all_results.extend(evidence_results)
        temporal_results, freshness_statuses = validate_action_temporal_state(
            validated,
            obligations,
            policy_bundle,
            enabled="temporal_validation" not in disabled,
        )
        all_results.extend(temporal_results)
        conflict_results, conflict_statuses = resolve_action_conflicts(
            validated,
            obligations,
            support_statuses,
            enabled="conflict_resolution" not in disabled,
        )
        all_results.extend(conflict_results)
        all_results = _unique_results(all_results)
        repair_requests = build_repair_requests(
            all_results,
            validated,
            policy_bundle,
            enabled="repair_protocol" not in disabled,
        )
    else:
        validated = None
        all_results = _unique_results(all_results)

    enforce_precedence = "policy_precedence" not in disabled
    decisions = _action_decisions(
        selected_actions=selected_actions,
        decision_envelope=envelope,
        all_results=all_results,
        support_statuses=support_statuses,
        freshness_statuses=freshness_statuses,
        conflict_statuses=conflict_statuses,
        repair_requests=repair_requests,
        enforce_precedence=enforce_precedence,
    )
    selected_ids = {item.action_id for item in decisions}
    global_results = [
        item for item in all_results if item.action_id is None or item.action_id not in selected_ids
    ]
    top_decision = aggregate_decision(
        (item.decision for item in decisions),
        global_results,
        enforce_precedence=enforce_precedence,
    )

    action_lookup = {
        str(item.get("action_id") or ""): deepcopy(item) for item in selected_actions
    }
    safety_approved = [
        action_lookup[item.action_id]
        for item in decisions
        if item.decision is SafetyDecisionStatus.APPROVED
    ]
    conditional = [
        action_lookup[item.action_id]
        for item in decisions
        if item.decision is SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION
    ]
    revision = [
        action_lookup[item.action_id]
        for item in decisions
        if item.decision is SafetyDecisionStatus.REVISION_REQUIRED
    ]
    blocked = [
        action_lookup[item.action_id]
        for item in decisions
        if item.decision in {
            SafetyDecisionStatus.BLOCKED,
            SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED,
        }
    ]
    if top_decision is SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED:
        safety_approved = []
        conditional = []

    confirmations = _required_confirmations(all_results, originals_confirmations)
    blocked_actions = _blocked_actions(originals_blocks, decisions)
    approved_compat = safety_approved + conditional
    if top_decision is SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED:
        approved_compat = []
    migration_revision_ids = []
    if top_decision is SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED:
        migration_agent = (
            original.get("agent_brain")
            if isinstance(original.get("agent_brain"), dict)
            else original
        )
        migration_revision_ids = sorted(
            {
                str(item.get("action_id") or "")
                for item in migration_agent.get("candidate_actions", [])
                if isinstance(item, dict) and item.get("action_id")
            }
        )
    failed_results = [item for item in all_results if not item.satisfied]
    findings = [
        {
            "finding_id": item.obligation.obligation_id,
            "severity": item.obligation.severity,
            "category": item.obligation.obligation_type.value,
            "title": item.reason_code,
            "detail": item.detail,
            "related_action_ids": [item.action_id] if item.action_id else [],
            "policy_id": item.obligation.policy_id,
            "failure_effect": item.obligation.failure_effect.value,
        }
        for item in failed_results
    ]
    requires_confirmation = bool(
        confirmations
        or top_decision
        in {
            SafetyDecisionStatus.APPROVED_WITH_CONFIRMATION,
            SafetyDecisionStatus.BLOCKED,
            SafetyDecisionStatus.UNAVAILABLE_FAIL_CLOSED,
        }
    )
    authority_source = (
        "escp_verified_selected_actions"
        if validated is not None
        else "legacy_input_adapter_unavailable_fail_closed"
    )

    core: dict[str, Any] = {
        "stage": "safety_checker_m2",
        "mode": "deterministic_action_safety_decision_and_assurance",
        "schema_version": SCHEMA_VERSION,
        "decision_status": top_decision.value,
        "status": legacy_status(top_decision),
        "allowed": top_decision is SafetyDecisionStatus.APPROVED,
        "action_authority_source": authority_source,
        "action_decisions": [item.to_dict() for item in decisions],
        "safety_obligations": [item.to_dict() for item in all_results],
        "unresolved_safety_issues": [item.to_dict() for item in failed_results],
        "release_constraints": {
            "safety_checker_authorizes_execution": False,
            "hitl_required_before_release": requires_confirmation,
            "releasable_state": "not_yet_releasable",
            "final_gate_required": True,
            "real_world_execution_allowed": False,
        },
        "repair_requests": [item.to_dict() for item in repair_requests],
        "policy_trace": {
            "policy_bundle_id": policy_bundle.bundle_id,
            "policy_bundle_sha256": policy_bundle.sha256,
            "policy_ids": sorted(policy_bundle.by_id),
            "precedence": [item.value for item in PRECEDENCE_LATTICE] + ["approved"],
            "precedence_enabled": enforce_precedence,
            "disabled_components": sorted(disabled),
        },
        "safety_approved_actions": safety_approved,
        "conditionally_approved_actions": conditional,
        "blocked_actions": blocked,
        "revision_required_actions": revision,
        "hitl_pending_actions": conditional,
        "releasable_actions": [],
        "approved_candidate_actions": approved_compat,
        "actions_requiring_revision": [
            item["action_id"] for item in revision if item.get("action_id")
        ] + migration_revision_ids,
        "blocked_actions_enforced": blocked_actions,
        "unsafe_actions": [
            item
            for item in sorted(
                {
                    str(action["action_id"])
                    for action in blocked + revision
                    if action.get("action_id")
                }
            )
        ],
        "required_confirmations": confirmations,
        "requires_human_confirmation": requires_confirmation,
        "safety_findings": findings,
        "safety_violations": findings,
        "summary": {
            "candidate_action_count": len(selected_actions),
            "approved_candidate_action_count": len(approved_compat),
            "conditionally_approved_action_count": len(conditional),
            "actions_requiring_revision_count": len(revision),
            "blocked_action_count": len(blocked_actions),
            "required_confirmation_count": len(confirmations),
            "safety_obligation_count": len(all_results),
            "failed_obligation_count": len(failed_results),
        },
        "operator_gate": {
            "assistive_response_status": top_decision.value,
            "field_execution_readiness": "not_authorized",
            "safety_checker_role": "final_assistive_action_safety_authority",
            "execution_authority": "external_authorized_command_structure",
            "safety_checker_authorizes_execution": False,
        },
        "risk_assessment": deepcopy(validated.risk_assessment if validated else {}),
        "hazard_flags": deepcopy(
            validated.agent_brain.get("hazard_flags", []) if validated else []
        ),
        "uncertainty_flags": deepcopy(
            validated.agent_brain.get("uncertainty_flags", []) if validated else []
        ),
        "all_risk_signals": deepcopy(
            validated.agent_brain.get("all_risk_signals", []) if validated else []
        ),
        "decision_gate": str(
            validated.agent_brain.get("decision_gate") if validated else ""
        ),
        "escp_verification_result": deepcopy(
            validated.escp.get("verification_result", {}) if validated else {}
        ),
        "escp_proof_carrying_supports": deepcopy(
            list(validated.proofs) if validated else []
        ),
        "real_world_execution_allowed": False,
        "reason": "Safety Checker controls assistive actions only and never authorizes real-world execution.",
        "evidence_insufficiency_threshold": evidence_insufficiency_threshold,
        "hitl_escalation_threshold": hitl_escalation_threshold,
        "next_stage": _next_stage(top_decision),
    }
    if "assurance_certificate" in disabled:
        certificate: dict[str, Any] = {
            "status": "ablated",
            "audit_complete": False,
            "real_world_execution_allowed": False,
        }
    else:
        certificate = build_assurance_certificate(
            decision_payload=core,
            validated=validated,
            original_payload=original,
            policy_bundle=policy_bundle,
            results=all_results,
            repair_requests=repair_requests,
        ).to_dict()
    return {**core, "assurance_certificate": certificate}


class SafetyChecker:
    def check(
        self,
        payload: dict[str, Any],
        *,
        runtime_config: Any = None,
        evaluation_time: str | datetime | None = None,
    ) -> dict[str, Any]:
        return run_safety_checker(
            payload,
            runtime_config=runtime_config,
            evaluation_time=evaluation_time,
        )


__all__ = ["KNOWN_ABLATIONS", "SCHEMA_VERSION", "SafetyChecker", "run_safety_checker"]
