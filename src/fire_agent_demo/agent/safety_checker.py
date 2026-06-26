from __future__ import annotations

from typing import Any


SAFE_ACTION_IDS_FOR_BLOCKED_ROUTES = {
    "ACT_ROUTE_AVOID_BLOCKED",
}

SAFE_ACTION_IDS_FOR_STALE_TARGETS = {
    "ACT_ROUTE_REFRESH_STALE",
    "ACT_REFRESH_DYNAMIC_STATE",
    "ACT_SMOKE_PROTECTION_CHECK",
    "ACT_ELECTRICAL_POWER_CHECK",
}

EVIDENCE_OPTIONAL_ACTION_IDS = {
    "ACT_REFRESH_DYNAMIC_STATE",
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

    summary = agent_brain.get("situation_summary", {})
    if isinstance(summary, dict):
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

    summary = agent_brain.get("situation_summary", {})
    if not isinstance(summary, dict):
        summary = {}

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
            findings.append(
                _make_finding(
                    finding_id="CHECK_MISSING_ELECTRICAL_POWER_CHECK",
                    severity="critical",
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
            findings.append(
                _make_finding(
                    finding_id="CHECK_MISSING_SMOKE_PROTECTION_CHECK",
                    severity="critical",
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

    summary = agent_brain.get("situation_summary", {})
    if not isinstance(summary, dict):
        summary = {}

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
                recommendation="Resolve or present these confirmations before final execution.",
            )
        )

    return findings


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


def run_safety_checker(payload: dict[str, Any]) -> dict[str, Any]:
    agent_brain = _unwrap_agent_brain(payload)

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

    findings = []
    findings.extend(candidate_findings)
    findings.extend(check_required_safety_gates(agent_brain))
    findings.extend(check_human_confirmation_gate(agent_brain))

    action_ids_requiring_revision = sorted(actions_requiring_revision)

    approved_candidate_actions = [
        action
        for action in candidate_actions
        if action.get("action_id") not in actions_requiring_revision
    ]

    requires_human_confirmation = bool(
        agent_brain.get("requires_human_confirmation")
        or required_confirmations
        or blocked_actions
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
        "summary": {
            "candidate_action_count": len(candidate_actions),
            "approved_candidate_action_count": len(approved_candidate_actions),
            "actions_requiring_revision_count": len(action_ids_requiring_revision),
            "blocked_action_count": len(blocked_actions),
            "required_confirmation_count": len(required_confirmations),
            "safety_finding_count": len(findings),
            "blocked_route_count": len(blocked_routes),
            "stale_item_count": len(stale_items),
        },
        "safety_findings": findings,
        "approved_candidate_actions": approved_candidate_actions,
        "actions_requiring_revision": action_ids_requiring_revision,
        "blocked_actions_enforced": blocked_actions,
        "required_confirmations": required_confirmations,
        "requires_human_confirmation": requires_human_confirmation,
        "next_stage": "human_in_the_loop"
        if requires_human_confirmation
        else "response_composer",
    }


class SafetyChecker:
    def check(self, payload: dict[str, Any]) -> dict[str, Any]:
        return run_safety_checker(payload)