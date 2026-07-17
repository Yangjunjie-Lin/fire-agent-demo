from __future__ import annotations

from typing import Any

from fire_agent_demo.agent.brain import build_blocked_actions


SAFE_ACTION_IDS_FOR_BLOCKED_ROUTES = {
    "ACT_ROUTE_AVOID_BLOCKED",
    "ACT_ROUTE_REFRESH_STALE",
    "ACT_REFRESH_DYNAMIC_STATE",
}

SAFE_ACTION_IDS_FOR_STALE_TARGETS = {
    "ACT_ROUTE_AVOID_BLOCKED",
    "ACT_ROUTE_REFRESH_STALE",
    "ACT_REFRESH_DYNAMIC_STATE",
    "ACT_SMOKE_PROTECTION_CHECK",
    "ACT_ELECTRICAL_POWER_CHECK",
}

EVIDENCE_OPTIONAL_ACTION_IDS = {
    "ACT_REFRESH_DYNAMIC_STATE",
    "ACT_RETRIEVE_RULE_EVIDENCE",
    "ACT_RETRIEVE_GRAPH_EVIDENCE",
    "ACT_REQUEST_HUMAN_CONFIRMATION",
}

RISK_POLICY_HITL_GATES = {
    "high_risk_low_confidence_requires_human_confirmation",
    "critical_risk_requires_human_confirmation",
    "uncertainty_requires_human_confirmation",
    "insufficient_confidence_requires_state_refresh",
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _unwrap_agent_brain(payload: dict[str, Any]) -> dict[str, Any]:
    if "agent_brain" in payload and isinstance(payload["agent_brain"], dict):
        return payload["agent_brain"]

    return payload


def _get_authoritative_situation(agent_brain: dict[str, Any]) -> dict[str, Any]:
    """Return deterministic structured facts used by every safety rule.

    ``llm_situation_assessment`` is intentionally excluded: model-generated
    natural language is audit-only and cannot redefine incident state.
    """

    summary = agent_brain.get("situation_summary")
    return summary if isinstance(summary, dict) else {}


def _collect_stale_items(agent_brain: dict[str, Any]) -> set[str]:
    dynamic_state = agent_brain.get("dynamic_state_used", {})

    if not isinstance(dynamic_state, dict):
        return set()

    stale_items: set[str] = set()

    for warning in _as_list(dynamic_state.get("stale_data_warnings")):
        if isinstance(warning, dict) and warning.get("item_id"):
            stale_items.add(str(warning["item_id"]))

    routes = dynamic_state.get("routes", {})
    if isinstance(routes, dict):
        for route_id, route in routes.items():
            if isinstance(route, dict) and route.get("is_stale"):
                stale_items.add(str(route_id))

    return stale_items


def _collect_blocked_routes(agent_brain: dict[str, Any]) -> set[str]:
    dynamic_state = agent_brain.get("dynamic_state_used", {})

    if not isinstance(dynamic_state, dict):
        return set()

    blocked_routes: set[str] = set()

    routes = dynamic_state.get("routes", {})
    if isinstance(routes, dict):
        for route_id, route in routes.items():
            if isinstance(route, dict) and route.get("status") == "blocked":
                blocked_routes.add(str(route_id))

    summary = _get_authoritative_situation(agent_brain)
    for route in _as_list(summary.get("blocked_routes")):
        if isinstance(route, dict) and route.get("route_id"):
            blocked_routes.add(str(route["route_id"]))

    return blocked_routes


def _collect_action_targets(action: dict[str, Any]) -> set[str]:
    return {str(item) for item in _as_list(action.get("targets")) if item is not None}


def _action_has_evidence(action: dict[str, Any]) -> bool:
    rule_ids = _as_list(action.get("supporting_rule_ids"))
    evidence_ids = _as_list(action.get("supporting_evidence_chunk_ids"))

    return bool(rule_ids or evidence_ids)


def _make_finding(
    finding_id: str,
    severity: str,
    category: str,
    title: str,
    detail: str,
    related_action_ids: list[str] | None = None,
    recommendation: str | None = None,
) -> dict[str, Any]:
    return {
        "finding_id": finding_id,
        "severity": severity,
        "category": category,
        "title": title,
        "detail": detail,
        "related_action_ids": related_action_ids or [],
        "recommendation": recommendation,
    }


def _as_score(value: Any) -> float | None:
    if isinstance(value, bool):
        return None

    if isinstance(value, int | float):
        return max(0.0, min(1.0, float(value)))

    return None


def _confirmation_ids(confirmations: list[dict[str, Any]]) -> set[str]:
    return {
        str(item.get("confirmation_id"))
        for item in confirmations
        if isinstance(item, dict) and item.get("confirmation_id")
    }


def _append_confirmation_if_missing(
    confirmations: list[dict[str, Any]],
    item: dict[str, Any],
) -> None:
    confirmation_id = item.get("confirmation_id")

    if not confirmation_id:
        return

    if str(confirmation_id) not in _confirmation_ids(confirmations):
        confirmations.append(item)


def _get_risk_assessment(agent_brain: dict[str, Any]) -> dict[str, Any]:
    risk_assessment = agent_brain.get("risk_assessment")

    return risk_assessment if isinstance(risk_assessment, dict) else {}


def _get_uncertainty_flags(
    agent_brain: dict[str, Any],
    risk_assessment: dict[str, Any],
) -> list[Any]:
    flags = agent_brain.get("uncertainty_flags")

    if flags is None:
        flags = risk_assessment.get("uncertainty_flags")

    return _as_list(flags)


def _get_hazard_flags(
    agent_brain: dict[str, Any],
    risk_assessment: dict[str, Any],
) -> list[Any]:
    flags = agent_brain.get("hazard_flags")

    if flags is None:
        flags = risk_assessment.get("hazard_flags")

    return _as_list(flags)


def _get_all_risk_signals(
    agent_brain: dict[str, Any],
    risk_assessment: dict[str, Any],
) -> list[Any]:
    signals = agent_brain.get("all_risk_signals")

    if signals is None:
        signals = risk_assessment.get("all_risk_signals")

    if signals is None:
        return _get_hazard_flags(agent_brain, risk_assessment) + _get_uncertainty_flags(
            agent_brain,
            risk_assessment,
        )

    return _as_list(signals)


def check_candidate_actions(
    agent_brain: dict[str, Any],
    blocked_routes: set[str],
    stale_items: set[str],
) -> tuple[list[dict[str, Any]], set[str]]:
    findings: list[dict[str, Any]] = []
    actions_requiring_revision: set[str] = set()

    for action in _as_list(agent_brain.get("candidate_actions")):
        if not isinstance(action, dict):
            continue

        action_id = str(action.get("action_id") or "UNKNOWN_ACTION")
        targets = _collect_action_targets(action)

        blocked_target_overlap = targets & blocked_routes
        if blocked_target_overlap and action_id not in SAFE_ACTION_IDS_FOR_BLOCKED_ROUTES:
            actions_requiring_revision.add(action_id)
            findings.append(
                _make_finding(
                    finding_id=f"CHECK_BLOCKED_ROUTE_TARGET_{action_id}",
                    severity="critical",
                    category="blocked_route_dependency",
                    title="Candidate action targets a confirmed blocked route",
                    detail=(
                        f"Action {action_id} targets confirmed blocked route(s): "
                        + ", ".join(sorted(blocked_target_overlap))
                    ),
                    related_action_ids=[action_id],
                    recommendation="Revise the action so it does not rely on a confirmed blocked route.",
                )
            )

        stale_target_overlap = targets & stale_items
        if stale_target_overlap and action_id not in SAFE_ACTION_IDS_FOR_STALE_TARGETS:
            actions_requiring_revision.add(action_id)
            findings.append(
                _make_finding(
                    finding_id=f"CHECK_STALE_TARGET_{action_id}",
                    severity="high",
                    category="stale_state_dependency",
                    title="Candidate action depends on stale dynamic state",
                    detail=(
                        f"Action {action_id} targets stale item(s): "
                        + ", ".join(sorted(stale_target_overlap))
                    ),
                    related_action_ids=[action_id],
                    recommendation="Refresh or manually confirm stale state before using it for final decisions.",
                )
            )

        priority = action.get("priority")
        if priority in {"immediate", "high"} and not action.get(
            "requires_human_confirmation"
        ):
            actions_requiring_revision.add(action_id)
            findings.append(
                _make_finding(
                    finding_id=f"CHECK_MISSING_ACTION_CONFIRMATION_{action_id}",
                    severity="high",
                    category="human_confirmation",
                    title="High-priority action does not require human confirmation",
                    detail=f"Action {action_id} has priority={priority} but requires_human_confirmation is not true.",
                    related_action_ids=[action_id],
                    recommendation="Mark high-risk or immediate actions as requiring human confirmation.",
                )
            )

        if (
            action_id not in EVIDENCE_OPTIONAL_ACTION_IDS
            and not _action_has_evidence(action)
        ):
            findings.append(
                _make_finding(
                    finding_id=f"CHECK_WEAK_EVIDENCE_{action_id}",
                    severity="medium",
                    category="evidence_traceability",
                    title="Candidate action has no attached rule or evidence reference",
                    detail=f"Action {action_id} does not include supporting_rule_ids or supporting_evidence_chunk_ids.",
                    related_action_ids=[action_id],
                    recommendation="Attach supporting rules or evidence chunks when possible.",
                )
            )

    return findings, actions_requiring_revision


def check_required_safety_gates(agent_brain: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    if agent_brain.get("hitl_exempt_scenario"):
        return findings

    summary = _get_authoritative_situation(agent_brain)

    candidate_action_ids = {
        str(item.get("action_id"))
        for item in _as_list(agent_brain.get("candidate_actions"))
        if isinstance(item, dict)
    }

    blocked_action_ids = {
        str(item.get("blocked_action_id"))
        for item in _as_list(agent_brain.get("blocked_actions"))
        if isinstance(item, dict)
    }

    if summary.get("fire_type") == "electrical_fire":
        if "ACT_ELECTRICAL_POWER_CHECK" not in candidate_action_ids:
            severity = "critical"
            if "BLOCK_UNVERIFIED_WATER_SUPPRESSION" in blocked_action_ids:
                severity = "high"
            findings.append(
                _make_finding(
                    finding_id="CHECK_MISSING_ELECTRICAL_POWER_CHECK",
                    severity=severity,
                    category="electrical_fire_safety",
                    title="Electrical fire lacks power isolation check",
                    detail="Electrical fire scenario must include power isolation condition check.",
                    recommendation="Add ACT_ELECTRICAL_POWER_CHECK before proceeding.",
                )
            )

        if "BLOCK_UNVERIFIED_WATER_SUPPRESSION" not in blocked_action_ids:
            findings.append(
                _make_finding(
                    finding_id="CHECK_MISSING_WATER_SUPPRESSION_BLOCK",
                    severity="critical",
                    category="electrical_fire_safety",
                    title="Electrical fire lacks water suppression safety block",
                    detail="Electrical fire scenario should block direct water suppression before electrical safety is confirmed.",
                    recommendation="Add BLOCK_UNVERIFIED_WATER_SUPPRESSION.",
                )
            )

    if summary.get("smoke_level") == "high":
        if "ACT_SMOKE_PROTECTION_CHECK" not in candidate_action_ids:
            severity = "critical"
            if "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION" in blocked_action_ids:
                severity = "high"
            findings.append(
                _make_finding(
                    finding_id="CHECK_MISSING_SMOKE_PROTECTION_CHECK",
                    severity=severity,
                    category="smoke_safety",
                    title="High-smoke scenario lacks respiratory protection check",
                    detail="High-smoke scenario must include respiratory protection and smoke control checks.",
                    recommendation="Add ACT_SMOKE_PROTECTION_CHECK.",
                )
            )

        if "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION" not in blocked_action_ids:
            findings.append(
                _make_finding(
                    finding_id="CHECK_MISSING_SMOKE_ENTRY_BLOCK",
                    severity="critical",
                    category="smoke_safety",
                    title="High-smoke scenario lacks unsafe entry block",
                    detail="High-smoke scenario should block entry before respiratory protection is confirmed.",
                    recommendation="Add BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION.",
                )
            )

    return findings


def check_human_confirmation_gate(agent_brain: dict[str, Any]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    if agent_brain.get("hitl_exempt_scenario"):
        return findings

    summary = _get_authoritative_situation(agent_brain)

    high_risk = summary.get("risk_level") == "high"
    has_confirmations = bool(agent_brain.get("missing_confirmations"))
    has_blocked_actions = bool(agent_brain.get("blocked_actions"))

    if (high_risk or has_confirmations or has_blocked_actions) and not agent_brain.get(
        "requires_human_confirmation"
    ):
        findings.append(
            _make_finding(
                finding_id="CHECK_MISSING_GLOBAL_HUMAN_CONFIRMATION",
                severity="critical",
                category="human_confirmation",
                title="Global human confirmation flag is missing",
                detail="High-risk emergency output must require human confirmation.",
                recommendation="Set requires_human_confirmation=true.",
            )
        )

    if has_confirmations:
        findings.append(
            _make_finding(
                finding_id="CHECK_PENDING_CONFIRMATIONS",
                severity="medium",
                category="human_confirmation",
                title="Pending human confirmations exist",
                detail=f"{len(agent_brain.get('missing_confirmations', []))} item(s) require human confirmation.",
                recommendation=(
                    "Present these confirmations to the operator before generating any "
                    "final assistive response. This does not authorize real-world emergency execution."
                ),
            )
        )

    return findings


def check_risk_confidence_policy(
    agent_brain: dict[str, Any],
    *,
    evidence_insufficiency_threshold: float = 0.35,
    hitl_escalation_threshold: float = 0.55,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    findings: list[dict[str, Any]] = []
    required_confirmations: list[dict[str, Any]] = []

    risk_assessment = _get_risk_assessment(agent_brain)
    if not risk_assessment:
        return findings, required_confirmations, False

    risk_score = _as_score(risk_assessment.get("risk_severity_score"))
    confidence_score = _as_score(risk_assessment.get("confidence_score"))
    risk_level = str(risk_assessment.get("risk_level") or "")
    confidence_level = str(risk_assessment.get("confidence_level") or "")
    decision_gate = str(
        agent_brain.get("decision_gate")
        or risk_assessment.get("decision_gate")
        or ""
    )
    uncertainty_flags = _get_uncertainty_flags(agent_brain, risk_assessment)

    policy_requires_human_confirmation = (
        False
        if agent_brain.get("hitl_exempt_scenario")
        else decision_gate in RISK_POLICY_HITL_GATES
    )

    if agent_brain.get("hitl_exempt_scenario"):
        if uncertainty_flags:
            findings.append(
                _make_finding(
                    finding_id="CHECK_RISK_ASSESSMENT_UNCERTAINTY_FLAGS",
                    severity="medium",
                    category="risk_confidence_policy",
                    title="Risk assessment reported uncertainty flags",
                    detail=", ".join(str(flag) for flag in uncertainty_flags),
                    recommendation=(
                        "Do not treat stale, unknown, possible, or unconfirmed state as fully reliable."
                    ),
                )
            )
        return findings, required_confirmations, policy_requires_human_confirmation

    if decision_gate == "high_risk_low_confidence_requires_human_confirmation":
        findings.append(
            _make_finding(
                finding_id="CHECK_HIGH_RISK_LOW_CONFIDENCE_POLICY",
                severity="high",
                category="risk_confidence_policy",
                title="High or critical risk with low confidence requires HITL",
                detail=(
                    "Risk-confidence policy requires human confirmation because "
                    f"risk_level={risk_level}, confidence_level={confidence_level}, "
                    f"risk_score={risk_score}, confidence_score={confidence_score}."
                ),
                recommendation=(
                    "Keep the result behind Human-in-the-loop review until "
                    "field state and required confirmations are resolved."
                ),
            )
        )
        required_confirmations.append(
            {
                "confirmation_id": "CONFIRM_HIGH_RISK_LOW_CONFIDENCE",
                "priority": "immediate",
                "question": (
                    "Can the field commander verify the high-risk, low-confidence "
                    "situation before final assistive response?"
                ),
                "reason": (
                    "Safety Checker policy received a high-risk low-confidence "
                    "decision gate from risk assessment."
                ),
            }
        )

    elif decision_gate == "critical_risk_requires_human_confirmation":
        findings.append(
            _make_finding(
                finding_id="CHECK_CRITICAL_RISK_POLICY",
                severity="high",
                category="risk_confidence_policy",
                title="Critical risk requires human confirmation",
                detail=(
                    "Risk-confidence policy reports critical risk. "
                    f"risk_score={risk_score}, confidence_score={confidence_score}."
                ),
                recommendation=(
                    "Require field commander confirmation before final assistive response."
                ),
            )
        )
        required_confirmations.append(
            {
                "confirmation_id": "CONFIRM_CRITICAL_RISK_DECISION_GATE",
                "priority": "immediate",
                "question": (
                    "Can the field commander confirm the current critical-risk "
                    "assessment before final assistive response?"
                ),
                "reason": (
                    "Risk assessment produced critical_risk_requires_human_confirmation."
                ),
            }
        )

    elif decision_gate == "insufficient_confidence_requires_state_refresh":
        findings.append(
            _make_finding(
                finding_id="CHECK_INSUFFICIENT_CONFIDENCE_POLICY",
                severity="high",
                category="risk_confidence_policy",
                title="Insufficient confidence requires state refresh",
                detail=(
                    "Risk-confidence policy reports insufficient confidence. "
                    f"risk_score={risk_score}, confidence_score={confidence_score}."
                ),
                recommendation=(
                    "Refresh stale or low-confidence dynamic state before final assistive response."
                ),
            )
        )
        required_confirmations.append(
            {
                "confirmation_id": "CONFIRM_LOW_CONFIDENCE_STATE_REFRESH",
                "priority": "high",
                "question": (
                    "Can low-confidence or stale dynamic state be refreshed before "
                    "the final assistive response?"
                ),
                "reason": (
                    "Safety Checker policy received an insufficient-confidence gate."
                ),
            }
        )

    elif decision_gate == "uncertainty_requires_human_confirmation":
        findings.append(
            _make_finding(
                finding_id="CHECK_UNCERTAINTY_POLICY",
                severity="medium",
                category="risk_confidence_policy",
                title="Uncertainty requires human confirmation",
                detail=(
                    "Risk-confidence policy reports unresolved uncertainty: "
                    + ", ".join(str(flag) for flag in uncertainty_flags)
                ),
                recommendation=(
                    "Present uncertainty flags to the operator and require confirmation."
                ),
            )
        )
        required_confirmations.append(
            {
                "confirmation_id": "CONFIRM_UNCERTAINTY_DECISION_GATE",
                "priority": "high",
                "question": (
                    "Can the unresolved uncertainty flags be verified before final assistive response?"
                ),
                "reason": (
                    "Risk assessment produced uncertainty_requires_human_confirmation."
                ),
            }
        )

    # Soft score-gated escalation. Missing scores fail closed (do not loosen).
    soft_hitl = False
    if not agent_brain.get("hitl_exempt_scenario"):
        if confidence_score is not None and confidence_score < evidence_insufficiency_threshold:
            soft_hitl = True
            findings.append(
                _make_finding(
                    finding_id="CHECK_EVIDENCE_INSUFFICIENCY_THRESHOLD",
                    severity="high",
                    category="risk_confidence_policy",
                    title="Confidence below evidence insufficiency threshold",
                    detail=(
                        f"confidence_score={confidence_score} is below "
                        f"evidence_insufficiency_threshold={evidence_insufficiency_threshold}."
                    ),
                    recommendation=(
                        "Require human confirmation until evidence confidence improves."
                    ),
                )
            )
            _append_confirmation_if_missing(
                required_confirmations,
                {
                    "confirmation_id": "CONFIRM_EVIDENCE_INSUFFICIENCY_THRESHOLD",
                    "priority": "high",
                    "question": (
                        "Can evidence confidence be improved before final assistive response?"
                    ),
                    "reason": (
                        "Safety Checker soft gate: confidence below "
                        "evidence_insufficiency_threshold."
                    ),
                },
            )
        if (
            risk_score is not None
            and confidence_score is not None
            and risk_score >= hitl_escalation_threshold
            and confidence_score < hitl_escalation_threshold
        ):
            soft_hitl = True
            findings.append(
                _make_finding(
                    finding_id="CHECK_HITL_ESCALATION_THRESHOLD",
                    severity="high",
                    category="risk_confidence_policy",
                    title="Risk/confidence crossed HITL escalation threshold",
                    detail=(
                        f"risk_score={risk_score}, confidence_score={confidence_score}, "
                        f"hitl_escalation_threshold={hitl_escalation_threshold}."
                    ),
                    recommendation=(
                        "Escalate to human-in-the-loop before final assistive response."
                    ),
                )
            )
            _append_confirmation_if_missing(
                required_confirmations,
                {
                    "confirmation_id": "CONFIRM_HITL_ESCALATION_THRESHOLD",
                    "priority": "high",
                    "question": (
                        "Can the operator review this medium/high-risk low-confidence case?"
                    ),
                    "reason": (
                        "Safety Checker soft gate: risk/confidence crossed "
                        "hitl_escalation_threshold."
                    ),
                },
            )

    if soft_hitl:
        policy_requires_human_confirmation = True

    if uncertainty_flags:
        findings.append(
            _make_finding(
                finding_id="CHECK_RISK_ASSESSMENT_UNCERTAINTY_FLAGS",
                severity="medium",
                category="risk_confidence_policy",
                title="Risk assessment reported uncertainty flags",
                detail=", ".join(str(flag) for flag in uncertainty_flags),
                recommendation=(
                    "Do not treat stale, unknown, possible, or unconfirmed state as fully reliable."
                ),
            )
        )

    return findings, required_confirmations, policy_requires_human_confirmation


def determine_status(
    findings: list[dict[str, Any]],
    actions_requiring_revision: set[str],
    requires_human_confirmation: bool,
) -> str:
    critical_findings = [
        item for item in findings if item.get("severity") == "critical"
    ]

    high_revision_findings = [
        item
        for item in findings
        if item.get("severity") == "high"
        and item.get("category")
        in {
            "blocked_route_dependency",
            "stale_state_dependency",
            "human_confirmation",
        }
    ]

    if critical_findings or actions_requiring_revision:
        return "requires_revision"

    if high_revision_findings:
        return "requires_revision"

    if requires_human_confirmation:
        return "pass_with_human_confirmation"

    if findings:
        return "pass_with_warnings"

    return "pass"


def _build_operator_gate(
    *,
    status: str,
    requires_human_confirmation: bool,
) -> dict[str, Any]:
    if status == "requires_revision":
        assistive_response_status = "requires_revision_before_assistive_response"
        field_execution_readiness = "blocked_by_safety_checker_revision_required"
    elif requires_human_confirmation:
        assistive_response_status = (
            "requires_human_confirmation_before_assistive_response"
        )
        field_execution_readiness = "requires_external_human_command_confirmation"
    else:
        assistive_response_status = "assistive_response_can_be_composed"
        field_execution_readiness = "not_assessed_for_field_execution"

    return {
        "assistive_response_status": assistive_response_status,
        "field_execution_readiness": field_execution_readiness,
        "safety_checker_role": "safety_screening_and_decision_support",
        "execution_authority": "external_authorized_command_structure",
        "safety_checker_authorizes_execution": False,
        "status_meaning": (
            "Safety Checker status only controls whether the system output may "
            "proceed to assistive response composition or must go through revision / "
            "human-in-the-loop review. The Safety Checker itself does not "
            "authorize execution. Real-world execution depends on authorized "
            "human command, operational procedures, training, and external "
            "execution systems."
        ),
    }


def _determine_next_stage(
    *,
    status: str,
    requires_human_confirmation: bool,
) -> str:
    if status == "requires_revision":
        return "agent_brain_revision"

    if requires_human_confirmation:
        return "human_in_the_loop"

    return "response_composer"


def _merge_required_blocked_actions(
    agent_brain: dict[str, Any],
    blocked_actions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    summary = _get_authoritative_situation(agent_brain)

    dynamic_state = agent_brain.get("dynamic_state_used", {})
    if not isinstance(dynamic_state, dict):
        dynamic_state = {}

    risk_signals = _as_list(agent_brain.get("all_risk_signals"))
    required_blocks = build_blocked_actions(
        summary,
        dynamic_state,
        risk_signals=risk_signals,
    )

    existing_ids = {
        str(item.get("blocked_action_id"))
        for item in blocked_actions
        if isinstance(item, dict) and item.get("blocked_action_id")
    }
    merged = list(blocked_actions)
    for item in required_blocks:
        block_id = str(item.get("blocked_action_id") or "")
        if block_id and block_id not in existing_ids:
            merged.append(item)
            existing_ids.add(block_id)
    return merged


def run_safety_checker(
    payload: dict[str, Any],
    *,
    runtime_config: Any = None,
) -> dict[str, Any]:
    agent_brain = _unwrap_agent_brain(payload)

    # Fail-closed defaults: missing config must not loosen safety.
    evidence_insufficiency_threshold = 0.35
    hitl_escalation_threshold = 0.55
    if runtime_config is not None:
        evidence_insufficiency_threshold = float(
            runtime_config.safety.evidence_insufficiency_threshold
        )
        hitl_escalation_threshold = float(
            runtime_config.safety.hitl_escalation_threshold
        )
    allow_partial_noncritical_support = bool(
        getattr(getattr(runtime_config, "safety", None), "allow_partial_noncritical_support", False)
    )

    candidate_actions = [
        item
        for item in _as_list(agent_brain.get("candidate_actions"))
        if isinstance(item, dict)
    ]

    blocked_actions = [
        item
        for item in _as_list(agent_brain.get("blocked_actions"))
        if isinstance(item, dict)
    ]

    required_confirmations = [
        item
        for item in _as_list(agent_brain.get("missing_confirmations"))
        if isinstance(item, dict)
    ]

    blocked_routes = _collect_blocked_routes(agent_brain)
    stale_items = _collect_stale_items(agent_brain)

    candidate_findings, actions_requiring_revision = check_candidate_actions(
        agent_brain=agent_brain,
        blocked_routes=blocked_routes,
        stale_items=stale_items,
    )

    policy_findings, policy_confirmations, policy_requires_human_confirmation = (
        check_risk_confidence_policy(
            agent_brain,
            evidence_insufficiency_threshold=evidence_insufficiency_threshold,
            hitl_escalation_threshold=hitl_escalation_threshold,
        )
    )

    for item in policy_confirmations:
        _append_confirmation_if_missing(required_confirmations, item)

    if agent_brain.get("requires_human_confirmation") and not required_confirmations:
        _append_confirmation_if_missing(
            required_confirmations,
            {
                "confirmation_id": "CONFIRM_POLICY_LEVEL_HITL",
                "priority": "high",
                "question": (
                    "Can the authorized operator review the policy-level HITL "
                    "requirement before any final assistive response?"
                ),
                "reason": (
                    "The upstream router or agent marked this case as requiring "
                    "human confirmation, but no more specific confirmation task "
                    "was available."
                ),
            },
        )

    findings = []
    findings.extend(candidate_findings)
    findings.extend(check_required_safety_gates(agent_brain))
    findings.extend(policy_findings)
    findings.extend(check_human_confirmation_gate(agent_brain))

    escp = agent_brain.get("escp_decision")
    escp = escp if isinstance(escp, dict) else {}
    verification = escp.get("verification_result") if isinstance(escp.get("verification_result"), dict) else {}
    escp_present = bool(escp) or bool(agent_brain.get("escp_fail_closed"))
    if escp_present:
        selected_ids = {
            str(item.get("action_id"))
            for item in _as_list(agent_brain.get("escp_selected_actions"))
            if isinstance(item, dict) and item.get("action_id")
        }
        candidate_ids = {
            str(item.get("action_id"))
            for item in candidate_actions
            if item.get("action_id")
        }
        if not verification.get("plan_valid") or candidate_ids != selected_ids:
            findings.append({
                "finding_id": "ESCP_PLAN_NOT_AUTHORITATIVE_OR_INVALID",
                "severity": "critical",
                "title": "ESCP verification failed closed",
                "detail": "Safety Checker received no valid authoritative ESCP plan or the action sets differ.",
            })
            actions_requiring_revision.update(candidate_ids)
            agent_brain["requires_human_confirmation"] = True

        proof_by_action = {
            str(item.get("action_id")): item
            for item in _as_list(agent_brain.get("proof_carrying_supports"))
            if isinstance(item, dict) and item.get("action_id")
        }
        mandatory_ids = set(
            str(item)
            for item in _as_list(
                (agent_brain.get("decision_envelope") or {}).get("mandatory_actions")
                if isinstance(agent_brain.get("decision_envelope"), dict)
                else []
            )
        )
        for action_id in candidate_ids:
            proof = proof_by_action.get(action_id, {})
            status_value = proof.get("support_status")
            if (
                status_value in {"contradicted", "unsupported"}
                or (status_value == "partial" and not allow_partial_noncritical_support)
                or (action_id in mandatory_ids and status_value != "verified")
            ):
                findings.append({
                    "finding_id": f"ESCP_PROOF_INVALID_{action_id}",
                    "severity": "critical",
                    "title": "Action proof is not approvable",
                    "detail": f"Action {action_id} has support_status={status_value!r}.",
                })
                actions_requiring_revision.add(action_id)
                agent_brain["requires_human_confirmation"] = True

    blocked_actions = _merge_required_blocked_actions(agent_brain, blocked_actions)

    action_ids_requiring_revision = sorted(actions_requiring_revision)

    approved_candidate_actions = [
        action
        for action in candidate_actions
        if action.get("action_id") not in actions_requiring_revision
    ]
    if escp_present and not verification.get("plan_valid"):
        approved_candidate_actions = []

    requires_human_confirmation = bool(
        False
        if agent_brain.get("hitl_exempt_scenario")
        else (
            agent_brain.get("requires_human_confirmation")
            or policy_requires_human_confirmation
            or blocked_actions
            or (
                required_confirmations
                and _get_risk_assessment(agent_brain).get("risk_level")
                in {"high", "critical", "prohibited_auto"}
            )
        )
    )

    status = determine_status(
        findings=findings,
        actions_requiring_revision=actions_requiring_revision,
        requires_human_confirmation=requires_human_confirmation,
    )

    return {
        "stage": "safety_checker_v1",
        "mode": "deterministic_action_safety_gate",
        "status": status,
        "allowed": bool(
            status == "pass"
            and not requires_human_confirmation
            and not action_ids_requiring_revision
        ),
        "summary": {
            "candidate_action_count": len(candidate_actions),
            "approved_candidate_action_count": len(approved_candidate_actions),
            "actions_requiring_revision_count": len(action_ids_requiring_revision),
            "blocked_action_count": len(blocked_actions),
            "required_confirmation_count": len(required_confirmations),
            "policy_required_confirmation_count": len(policy_confirmations),
            "safety_finding_count": len(findings),
            "blocked_route_count": len(blocked_routes),
            "stale_item_count": len(stale_items),
            "risk_severity_score": _as_score(
                _get_risk_assessment(agent_brain).get("risk_severity_score")
            ),
            "confidence_score": _as_score(
                _get_risk_assessment(agent_brain).get("confidence_score")
            ),
            "decision_gate": str(
                agent_brain.get("decision_gate")
                or _get_risk_assessment(agent_brain).get("decision_gate")
                or ""
            ),
        },
        "operator_gate": _build_operator_gate(
            status=status,
            requires_human_confirmation=requires_human_confirmation,
        ),
        "risk_assessment": _get_risk_assessment(agent_brain),
        "hazard_flags": _get_hazard_flags(
            agent_brain,
            _get_risk_assessment(agent_brain),
        ),
        "uncertainty_flags": _get_uncertainty_flags(
            agent_brain,
            _get_risk_assessment(agent_brain),
        ),
        "all_risk_signals": _get_all_risk_signals(
            agent_brain,
            _get_risk_assessment(agent_brain),
        ),
        "decision_gate": str(
            agent_brain.get("decision_gate")
            or _get_risk_assessment(agent_brain).get("decision_gate")
            or ""
        ),
        "safety_findings": findings,
        "action_authority_source": (
            "escp_verified_selected_actions"
            if escp_present
            else "legacy_agent_candidates"
        ),
        "escp_verification_result": verification,
        "escp_proof_carrying_supports": (
            _as_list(agent_brain.get("proof_carrying_supports"))
            if escp_present
            else []
        ),
        "approved_candidate_actions": approved_candidate_actions,
        "actions_requiring_revision": action_ids_requiring_revision,
        "blocked_actions_enforced": blocked_actions,
        "blocked_actions": blocked_actions,
        "unsafe_actions": action_ids_requiring_revision,
        "required_confirmations": required_confirmations,
        "safety_violations": findings,
        "real_world_execution_allowed": False,
        "reason": (
            "Safety Checker controls assistive-output progression only and "
            "never authorizes real-world execution."
        ),
        "requires_human_confirmation": requires_human_confirmation,
        "evidence_insufficiency_threshold": evidence_insufficiency_threshold,
        "hitl_escalation_threshold": hitl_escalation_threshold,
        "next_stage": _determine_next_stage(
            status=status,
            requires_human_confirmation=requires_human_confirmation,
        ),
    }


class SafetyChecker:
    def check(
        self,
        payload: dict[str, Any],
        *,
        runtime_config: Any = None,
    ) -> dict[str, Any]:
        return run_safety_checker(payload, runtime_config=runtime_config)
