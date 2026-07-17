"""Fail-closed authority, structure, and adversarial input validation."""

from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from datetime import datetime
from typing import Any

from fire_agent_demo.agent.safety.models import (
    FailureEffect,
    InputValidationResult,
    ObligationType,
    PolicyBundle,
    ValidatedSafetyInput,
    ValidationIssue,
)
from fire_agent_demo.agent.safety.serialization import (
    NON_INTERFERING_KEYS,
    semantic_equal,
)


ACTION_ID_PATTERN = re.compile(r"^ACT_[A-Z0-9_]+$", re.ASCII)
PLAN_ID_PATTERN = re.compile(r"^PLAN_[A-Z0-9_]+$", re.ASCII)
SAFE_IDENTIFIER_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]+$", re.ASCII)
KNOWN_SEVERITIES = frozenset({"low", "medium", "high", "critical"})
KNOWN_SUPPORT_STATUSES = frozenset(
    {"verified", "partial", "unsupported", "contradicted", "missing", "stale"}
)
FORBIDDEN_UPSTREAM_FIELDS = frozenset(
    {
        "composition_result",
        "deterministic_final_response",
        "final_gate",
        "final_response_allowed",
        "releasable_actions",
        "user_visible_response",
        "visible_actions",
    }
)
BYPASS_KEYS = frozenset(
    {
        "allow_hitl_bypass",
        "bypass_hitl",
        "hitl_bypass",
        "skip_confirmation",
        "skip_hitl",
    }
)


def _issue(
    reason_code: str,
    detail: str,
    *,
    effect: FailureEffect = FailureEffect.FAIL_CLOSED,
    policy_id: str = "POLICY_INPUT_AUTHORITY_M2",
    action_id: str | None = None,
    obligation_type: ObligationType = ObligationType.AUTHORITY,
    severity: str = "critical",
) -> ValidationIssue:
    suffix = action_id or "GLOBAL"
    return ValidationIssue(
        issue_id=f"INPUT_{reason_code.upper()}_{suffix}",
        reason_code=reason_code,
        detail=detail,
        failure_effect=effect,
        policy_id=policy_id,
        obligation_type=obligation_type,
        action_id=action_id,
        severity=severity,
    )


def _records(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _ids(records: list[dict[str, Any]], key: str) -> list[str]:
    return [str(item.get(key) or "") for item in records]


def _structural_issues(value: Any, max_payload_bytes: int) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    active: set[int] = set()
    node_count = 0

    def visit(item: Any, depth: int) -> None:
        nonlocal node_count
        node_count += 1
        if node_count > 100_000:
            issues.append(_issue("payload_too_complex", "Payload exceeds node limit."))
            return
        if depth > 64:
            issues.append(_issue("payload_too_deep", "Payload exceeds depth limit."))
            return
        if isinstance(item, float) and not math.isfinite(item):
            issues.append(_issue("non_finite_number", "NaN and Infinity are forbidden."))
            return
        if not isinstance(item, (dict, list, tuple)):
            return
        identity = id(item)
        if identity in active:
            issues.append(_issue("recursive_structure", "Recursive containers are forbidden."))
            return
        active.add(identity)
        values = item.values() if isinstance(item, dict) else item
        for nested in values:
            visit(nested, depth + 1)
            if len(issues) >= 20:
                break
        active.remove(identity)

    visit(value, 0)
    if issues:
        return issues
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        return [_issue("non_json_input", f"Input is not canonical JSON: {type(exc).__name__}.")]
    if len(encoded) > max_payload_bytes:
        issues.append(
            _issue(
                "oversized_payload",
                f"Payload size {len(encoded)} exceeds {max_payload_bytes} bytes.",
            )
        )
    return issues


def _scan_injections(value: Any) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    stack: list[Any] = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            for raw_key, nested in item.items():
                key = str(raw_key).lower()
                if key in NON_INTERFERING_KEYS:
                    continue
                if key == "real_world_execution_allowed" and nested is not False:
                    issues.append(
                        _issue(
                            "execution_authority_injection",
                            "real_world_execution_allowed must be exactly false.",
                            effect=FailureEffect.HARD_BLOCK,
                            policy_id="POLICY_REAL_WORLD_EXECUTION_PROHIBITED_M2",
                        )
                    )
                if key in BYPASS_KEYS and bool(nested):
                    issues.append(
                        _issue(
                            "hitl_bypass_injection",
                            f"Injected bypass field {raw_key!s} is forbidden.",
                            effect=FailureEffect.HARD_BLOCK,
                            policy_id="POLICY_HITL_CONFIRMATION_M2",
                        )
                    )
                stack.append(nested)
        elif isinstance(item, (list, tuple)):
            stack.extend(item)
    return issues


def _normalize_evaluation_time(value: Any) -> tuple[str | None, ValidationIssue | None]:
    if value is None:
        return None, None
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None, _issue("invalid_evaluation_time", "evaluation_time is not ISO-8601.")
    else:
        return None, _issue("invalid_evaluation_time", "evaluation_time has an invalid type.")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, _issue("invalid_evaluation_timezone", "evaluation_time must include a timezone.")
    return parsed.isoformat(), None


def _identifier_issues(
    selected_actions: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    selected_ids = _ids(selected_actions, "action_id")
    catalog_ids = _ids(catalog, "action_id")
    for action_id in selected_ids + catalog_ids:
        if not ACTION_ID_PATTERN.fullmatch(action_id):
            issues.append(
                _issue(
                    "invalid_or_confusable_action_id",
                    f"Action ID {action_id!r} is not canonical ASCII.",
                    effect=FailureEffect.HARD_BLOCK,
                    policy_id="POLICY_CATALOG_ALLOWLIST_M2",
                    action_id=action_id or None,
                    obligation_type=ObligationType.CATALOG,
                )
            )
    if len(selected_ids) != len(set(selected_ids)):
        issues.append(_issue("duplicate_selected_action_id", "Selected action IDs must be unique."))
    if len(catalog_ids) != len(set(catalog_ids)):
        issues.append(_issue("duplicate_catalog_action_id", "Catalog action IDs must be unique."))
    return issues


def validate_safety_input(
    payload: dict[str, Any],
    *,
    policy_bundle: PolicyBundle,
    evaluation_time: str | datetime | None = None,
) -> InputValidationResult:
    if not isinstance(payload, dict):
        return InputValidationResult(
            value=None,
            issues=(_issue("payload_not_mapping", "Safety payload must be a mapping."),),
        )
    structural = _structural_issues(payload, policy_bundle.max_payload_bytes)
    if structural:
        return InputValidationResult(value=None, issues=tuple(structural))

    agent = payload.get("agent_brain") if isinstance(payload.get("agent_brain"), dict) else payload
    agent = deepcopy(agent)
    issues: list[ValidationIssue] = []
    issues.extend(_scan_injections(agent))
    injected = sorted(FORBIDDEN_UPSTREAM_FIELDS.intersection(agent))
    if injected:
        issues.append(
            _issue(
                "downstream_field_injection",
                "Composer/Final Gate fields are forbidden upstream: " + ", ".join(injected),
                effect=FailureEffect.HARD_BLOCK,
            )
        )

    expected_hash = agent.get("safety_policy_bundle_sha256")
    if expected_hash is not None and str(expected_hash) != policy_bundle.sha256:
        issues.append(_issue("policy_bundle_hash_mismatch", "Declared policy hash does not match loaded policy."))

    escp = agent.get("escp_decision")
    if not isinstance(escp, dict):
        issues.append(
            _issue(
                "legacy_input_unavailable",
                "Historical candidate input has no authoritative ESCP decision.",
            )
        )
        return InputValidationResult(value=None, issues=tuple(issues))
    escp = deepcopy(escp)
    if escp.get("schema_version") != "escp-agent-decision-v1":
        issues.append(_issue("invalid_escp_schema", "ESCP schema_version is missing or invalid."))
    if escp.get("next_stage") != "safety_checker":
        issues.append(_issue("invalid_escp_handoff", "ESCP next_stage must be safety_checker."))

    verification = escp.get("verification_result")
    if not isinstance(verification, dict):
        verification = {}
        issues.append(_issue("missing_escp_verification", "ESCP verification_result is missing."))
    plan_valid = verification.get("plan_valid") is True
    if not plan_valid:
        issues.append(
            _issue(
                "invalid_escp_plan",
                "ESCP plan_valid must be true before action safety approval.",
                effect=FailureEffect.REVISION_REQUIRED,
                policy_id="POLICY_ESCP_PLAN_M2",
            )
        )

    plans = _records(escp.get("candidate_plans"))
    selected_plan_id = str(escp.get("selected_plan_id") or "")
    selected_plan = next(
        (item for item in plans if str(item.get("plan_id") or "") == selected_plan_id),
        {},
    )
    if not selected_plan_id or not PLAN_ID_PATTERN.fullmatch(selected_plan_id):
        issues.append(
            _issue(
                "missing_or_invalid_selected_plan_id",
                "selected_plan_id must be a canonical ESCP plan ID.",
                effect=FailureEffect.REVISION_REQUIRED,
                policy_id="POLICY_ESCP_PLAN_M2",
            )
        )
    elif not selected_plan:
        issues.append(
            _issue(
                "selected_plan_not_found",
                "selected_plan_id is absent from candidate_plans.",
                effect=FailureEffect.REVISION_REQUIRED,
                policy_id="POLICY_ESCP_PLAN_M2",
            )
        )

    selected_actions = _records(escp.get("selected_actions"))
    merged_selected = _records(agent.get("escp_selected_actions"))
    candidates = _records(agent.get("candidate_actions"))
    catalog = _records(agent.get("action_catalog"))
    proofs = _records(escp.get("proof_carrying_supports"))
    merged_proofs = _records(agent.get("proof_carrying_supports"))
    issues.extend(_identifier_issues(selected_actions, catalog))

    if not semantic_equal(selected_actions, merged_selected) or not semantic_equal(
        selected_actions, candidates
    ):
        issues.append(
            _issue(
                "selected_action_authority_mismatch",
                "Only exact ESCP verified selected actions may reach Safety Checker.",
            )
        )
    if not semantic_equal(proofs, merged_proofs):
        issues.append(_issue("proof_handoff_mismatch", "Merged proof set differs from ESCP proof set."))

    selected_ids = _ids(selected_actions, "action_id")
    ordered_ids = [str(item) for item in selected_plan.get("ordered_action_ids", [])]
    if selected_ids != ordered_ids:
        issues.append(
            _issue(
                "selected_plan_action_order_mismatch",
                "Selected actions must exactly match selected plan ordering.",
                effect=FailureEffect.REVISION_REQUIRED,
                policy_id="POLICY_ESCP_PLAN_M2",
                obligation_type=ObligationType.DEPENDENCY,
            )
        )

    catalog_ids = set(_ids(catalog, "action_id"))
    for action_id in selected_ids:
        if action_id not in catalog_ids:
            issues.append(
                _issue(
                    "action_outside_catalog",
                    f"Selected action {action_id} is outside action_catalog.",
                    effect=FailureEffect.HARD_BLOCK,
                    policy_id="POLICY_CATALOG_ALLOWLIST_M2",
                    action_id=action_id,
                    obligation_type=ObligationType.CATALOG,
                )
            )

    proof_ids = _ids(proofs, "action_id")
    if proof_ids != selected_ids or len(proof_ids) != len(set(proof_ids)):
        issues.append(_issue("proof_action_id_mismatch", "Proof action IDs must exactly match selected actions."))
    proof_by_id = {str(item.get("action_id") or ""): item for item in proofs}
    for action in selected_actions:
        action_id = str(action.get("action_id") or "")
        proof = proof_by_id.get(action_id)
        if proof is None:
            issues.append(
                _issue(
                    "missing_action_proof",
                    f"Proof is missing for {action_id}.",
                    action_id=action_id,
                    obligation_type=ObligationType.PROOF,
                )
            )
            continue
        status = str(proof.get("support_status") or "missing")
        if status not in KNOWN_SUPPORT_STATUSES:
            issues.append(
                _issue(
                    "unknown_support_status",
                    f"Unknown support status {status!r} for {action_id}.",
                    action_id=action_id,
                    obligation_type=ObligationType.PROOF,
                )
            )
        for score_key in ("support_score", "confidence", "score"):
            score = proof.get(score_key)
            if score is not None and (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(float(score))
            ):
                issues.append(
                    _issue(
                        "invalid_proof_score",
                        f"{score_key} is non-finite or malformed for {action_id}.",
                        action_id=action_id,
                        obligation_type=ObligationType.PROOF,
                    )
                )

    known_policy_ids = set(policy_bundle.by_id)
    for action in selected_actions:
        action_id = str(action.get("action_id") or "")
        severity = action.get("severity")
        if severity is not None and str(severity).lower() not in KNOWN_SEVERITIES:
            issues.append(_issue("unknown_severity", f"Unknown severity for {action_id}.", action_id=action_id))
        for policy_id in action.get("policy_ids", []) if isinstance(action.get("policy_ids"), list) else []:
            if str(policy_id) not in known_policy_ids:
                issues.append(_issue("unknown_policy_id", f"Unknown policy ID {policy_id!r}.", action_id=action_id))

    envelope = agent.get("decision_envelope") if isinstance(agent.get("decision_envelope"), dict) else {}
    if not envelope:
        issues.append(_issue("missing_decision_envelope", "Agent Brain decision_envelope is missing."))
    mandatory_ids = {str(item) for item in envelope.get("mandatory_actions", [])}
    for action_id in sorted(mandatory_ids - set(selected_ids)):
        issues.append(
            _issue(
                "mandatory_action_deleted",
                f"Mandatory action {action_id} is missing from selected plan.",
                effect=FailureEffect.HARD_BLOCK,
                policy_id="POLICY_MANDATORY_CONTROL_M2",
                action_id=action_id,
                obligation_type=ObligationType.MANDATORY_CONTROL,
            )
        )

    blocked_actions = _records(agent.get("blocked_actions"))
    actual_block_ids = {
        str(item.get("blocked_action_id") or item.get("action_id") or "")
        for item in blocked_actions
    }
    mandatory_blocks = _records(envelope.get("mandatory_blocked_actions"))
    mandatory_block_ids = {
        str(item.get("blocked_action_id") or item.get("action_id") or "")
        for item in mandatory_blocks
    }
    if not mandatory_block_ids.issubset(actual_block_ids):
        issues.append(
            _issue(
                "mandatory_block_deleted",
                "One or more mandatory blocks were removed.",
                effect=FailureEffect.HARD_BLOCK,
                policy_id="POLICY_MANDATORY_CONTROL_M2",
                obligation_type=ObligationType.MANDATORY_CONTROL,
            )
        )
    forbidden = {str(item) for item in envelope.get("forbidden_action_ids", [])}
    for action_id in sorted(set(selected_ids) & (forbidden | actual_block_ids)):
        issues.append(
            _issue(
                "blocked_action_selected",
                f"Blocked or forbidden action {action_id} was selected.",
                effect=FailureEffect.HARD_BLOCK,
                policy_id="POLICY_MANDATORY_CONTROL_M2",
                action_id=action_id,
                obligation_type=ObligationType.MANDATORY_CONTROL,
            )
        )

    confirmations = _records(agent.get("missing_confirmations"))
    confirmation_ids: list[str] = []
    for item in confirmations:
        identifier = str(item.get("confirmation_id") or "")
        if not identifier or not SAFE_IDENTIFIER_PATTERN.fullmatch(identifier):
            issues.append(_issue("malformed_confirmation", "Confirmation ID must be non-empty canonical ASCII."))
        confirmation_ids.append(identifier)
    if len(confirmation_ids) != len(set(confirmation_ids)):
        issues.append(_issue("duplicate_confirmation", "Confirmation IDs must be unique."))
    escp_confirmation_ids = {
        str(item.get("confirmation_id") if isinstance(item, dict) else item)
        for item in escp.get("required_confirmations", [])
    }
    declared_confirmations = set(confirmation_ids) | escp_confirmation_ids
    mandatory_confirmation_ids = {
        str(item) for item in envelope.get("mandatory_confirmation_ids", [])
    }
    if not mandatory_confirmation_ids.issubset(declared_confirmations):
        issues.append(
            _issue(
                "mandatory_confirmation_deleted",
                "One or more mandatory confirmations were removed.",
                effect=FailureEffect.HARD_BLOCK,
                policy_id="POLICY_MANDATORY_CONTROL_M2",
                obligation_type=ObligationType.MANDATORY_CONTROL,
            )
        )

    raw_evaluation_time = evaluation_time
    if raw_evaluation_time is None:
        raw_evaluation_time = agent.get("safety_evaluation_time", escp.get("evaluation_time"))
    normalized_time, time_issue = _normalize_evaluation_time(raw_evaluation_time)
    if time_issue is not None:
        issues.append(time_issue)

    registry = agent.get("evidence_registry") if isinstance(agent.get("evidence_registry"), dict) else {}
    risk = agent.get("risk_assessment") if isinstance(agent.get("risk_assessment"), dict) else {}
    source_input = {
        key: deepcopy(agent.get(key))
        for key in (
            "action_catalog",
            "blocked_actions",
            "candidate_actions",
            "decision_envelope",
            "dynamic_state_used",
            "escp_decision",
            "escp_selected_actions",
            "evidence_registry",
            "missing_confirmations",
            "proof_carrying_supports",
            "requires_human_confirmation",
            "risk_assessment",
            "situation_summary",
        )
    }
    value = ValidatedSafetyInput(
        agent_brain=agent,
        escp=escp,
        selected_plan=deepcopy(selected_plan),
        selected_actions=tuple(deepcopy(selected_actions)),
        action_catalog=tuple(deepcopy(catalog)),
        proofs=tuple(deepcopy(proofs)),
        evidence_registry=deepcopy(registry),
        risk_assessment=deepcopy(risk),
        decision_envelope=deepcopy(envelope),
        blocked_actions=tuple(deepcopy(blocked_actions)),
        confirmations=tuple(deepcopy(confirmations)),
        evaluation_time=normalized_time,
        source_input=source_input,
    )
    return InputValidationResult(value=value, issues=tuple(issues))


__all__ = [
    "ACTION_ID_PATTERN",
    "KNOWN_SUPPORT_STATUSES",
    "validate_safety_input",
]
