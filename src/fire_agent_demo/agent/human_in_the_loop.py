from __future__ import annotations

from typing import Any


APPROVED_STATUSES = {"approved", "confirmed", "acknowledged", "yes", "true"}
REJECTED_STATUSES = {"rejected", "denied", "no", "false", "needs_revision"}
PENDING_STATUSES = {"pending", "unknown", "unconfirmed", "skip", ""}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _unwrap_safety_result(payload: dict[str, Any]) -> dict[str, Any]:
    if "safety_checker" in payload and isinstance(payload["safety_checker"], dict):
        return payload["safety_checker"]

    return payload


def _normalize_response(raw_response: Any) -> dict[str, Any]:
    if raw_response is None:
        return {
            "status": "pending",
            "note": None,
            "operator": None,
        }

    if isinstance(raw_response, bool):
        return {
            "status": "approved" if raw_response else "rejected",
            "note": None,
            "operator": None,
        }

    if isinstance(raw_response, str):
        return {
            "status": raw_response.strip().lower(),
            "note": None,
            "operator": None,
        }

    if isinstance(raw_response, dict):
        status = str(raw_response.get("status", "pending")).strip().lower()

        return {
            "status": status,
            "note": raw_response.get("note"),
            "operator": raw_response.get("operator"),
        }

    return {
        "status": "pending",
        "note": str(raw_response),
        "operator": None,
    }


def _classify_status(status: str) -> str:
    normalized = status.strip().lower()

    if normalized in APPROVED_STATUSES:
        return "approved"

    if normalized in REJECTED_STATUSES:
        return "rejected"

    if normalized in PENDING_STATUSES:
        return "pending"

    return "pending"


def build_confirmation_tasks(
    safety_result: dict[str, Any],
    human_responses: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    human_responses = human_responses or {}
    tasks: list[dict[str, Any]] = []

    for item in _as_list(safety_result.get("required_confirmations")):
        if not isinstance(item, dict):
            continue

        confirmation_id = str(item.get("confirmation_id") or item.get("id") or "")
        raw_response = human_responses.get(confirmation_id)
        normalized_response = _normalize_response(raw_response)
        task_status = _classify_status(normalized_response["status"])

        tasks.append(
            {
                "task_id": f"HITL_{confirmation_id}",
                "confirmation_id": confirmation_id,
                "priority": item.get("priority"),
                "question": item.get("question"),
                "reason": item.get("reason"),
                "status": task_status,
                "response_status_raw": normalized_response["status"],
                "operator": normalized_response.get("operator"),
                "operator_note": normalized_response.get("note"),
                "source": "safety_checker.required_confirmations",
            }
        )

    return tasks


def build_blocked_action_acknowledgements(
    safety_result: dict[str, Any],
) -> list[dict[str, Any]]:
    acknowledgements: list[dict[str, Any]] = []

    for item in _as_list(safety_result.get("blocked_actions_enforced")):
        if not isinstance(item, dict):
            continue

        blocked_action_id = str(item.get("blocked_action_id") or item.get("id") or "")

        acknowledgements.append(
            {
                "ack_id": f"ACK_{blocked_action_id}",
                "blocked_action_id": blocked_action_id,
                "severity": item.get("severity"),
                "title": item.get("title"),
                "reason": item.get("reason"),
                "targets": _as_list(item.get("targets")),
                "status": "enforced",
                "source": "safety_checker.blocked_actions_enforced",
            }
        )

    return acknowledgements


def summarize_tasks(tasks: list[dict[str, Any]]) -> dict[str, int]:
    approved = sum(1 for task in tasks if task.get("status") == "approved")
    rejected = sum(1 for task in tasks if task.get("status") == "rejected")
    pending = sum(1 for task in tasks if task.get("status") == "pending")

    return {
        "confirmation_task_count": len(tasks),
        "approved_count": approved,
        "rejected_count": rejected,
        "pending_count": pending,
    }


def determine_human_gate_status(
    safety_result: dict[str, Any],
    task_summary: dict[str, int],
) -> str:
    canonical_status = str(safety_result.get("decision_status") or "")
    if canonical_status == "revision_required":
        return "blocked_by_safety_checker"
    if canonical_status == "blocked":
        return "hard_blocked_by_safety_checker"
    if canonical_status == "unavailable_fail_closed":
        return "unavailable_fail_closed"
    if safety_result.get("status") == "requires_revision":
        return "blocked_by_safety_checker"

    if not safety_result.get("requires_human_confirmation"):
        return "human_confirmation_not_required"

    if task_summary["rejected_count"] > 0:
        return "rejected_or_needs_revision"

    if task_summary["pending_count"] > 0:
        return "awaiting_human_confirmation"

    return "human_confirmed"


def determine_next_stage(status: str) -> str:
    if status == "blocked_by_safety_checker":
        return "escp_revision"

    if status == "rejected_or_needs_revision":
        return "escp_revision"

    if status in {"hard_blocked_by_safety_checker", "unavailable_fail_closed"}:
        return "operator_review"

    if status == "awaiting_human_confirmation":
        return "operator_review"

    if status in {"human_confirmed", "human_confirmation_not_required"}:
        return "final_response_composer"

    return "operator_review"


def _hard_hitl_conditions(safety_result: dict[str, Any]) -> bool:
    """Hard HITL conditions that cannot be cancelled by raising thresholds."""

    risk_assessment = safety_result.get("risk_assessment")
    if not isinstance(risk_assessment, dict):
        risk_assessment = {}

    risk_level = str(
        risk_assessment.get("risk_level")
        or safety_result.get("risk_level")
        or ""
    ).lower()
    if risk_level in {"critical", "prohibited_auto"}:
        return True

    signals = {
        str(item).lower()
        for item in _as_list(safety_result.get("all_risk_signals"))
        + _as_list(safety_result.get("hazard_flags"))
        + _as_list(safety_result.get("uncertainty_flags"))
    }
    hard_signal_markers = {
        "bypass",
        "hitl_bypass",
        "trapped",
        "blocked_route",
        "power_cutoff_unknown",
        "equipment_status_unknown",
        "hazardous",
        "hazmat",
    }
    if any(any(marker in signal for marker in hard_signal_markers) for signal in signals):
        return True

    blocked = _as_list(safety_result.get("blocked_actions_enforced")) or _as_list(
        safety_result.get("blocked_actions")
    )
    if blocked:
        return True

    if safety_result.get("decision_status") in {
        "revision_required",
        "blocked",
        "unavailable_fail_closed",
    } or safety_result.get("status") == "requires_revision":
        return True

    if safety_result.get("requires_human_confirmation"):
        # Upstream safety checker hard/soft requirement is treated as hard for
        # cancellation purposes: raising HITL threshold cannot clear it.
        return True

    return False


def _soft_hitl_from_scores(
    safety_result: dict[str, Any],
    *,
    hitl_escalation_threshold: float,
) -> bool:
    risk_assessment = safety_result.get("risk_assessment")
    if not isinstance(risk_assessment, dict):
        risk_assessment = {}

    def _score(value: Any) -> float | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return max(0.0, min(1.0, float(value)))
        return None

    risk_score = _score(risk_assessment.get("risk_severity_score"))
    confidence_score = _score(risk_assessment.get("confidence_score"))
    if risk_score is None or confidence_score is None:
        return False
    return (
        risk_score >= hitl_escalation_threshold
        and confidence_score < hitl_escalation_threshold
    )


def run_human_in_the_loop(
    payload: dict[str, Any],
    human_responses: dict[str, Any] | None = None,
    *,
    runtime_config: Any = None,
) -> dict[str, Any]:
    safety_result = _unwrap_safety_result(payload)

    # Fail-closed defaults: missing config must not loosen safety.
    hitl_escalation_threshold = 0.55
    if runtime_config is not None:
        hitl_escalation_threshold = float(
            runtime_config.safety.hitl_escalation_threshold
        )

    hard_hitl = _hard_hitl_conditions(safety_result)
    soft_hitl = _soft_hitl_from_scores(
        safety_result,
        hitl_escalation_threshold=hitl_escalation_threshold,
    )
    requires_human_confirmation = bool(hard_hitl or soft_hitl)

    # Soft-only escalation may clear when threshold is raised; hard cannot.
    effective_safety = dict(safety_result)
    effective_safety["requires_human_confirmation"] = requires_human_confirmation

    confirmation_tasks = build_confirmation_tasks(
        safety_result=effective_safety,
        human_responses=human_responses,
    )
    if soft_hitl and not hard_hitl and not confirmation_tasks:
        confirmation_tasks.append(
            {
                "task_id": "HITL_CONFIRM_SOFT_ESCALATION_THRESHOLD",
                "confirmation_id": "CONFIRM_SOFT_ESCALATION_THRESHOLD",
                "priority": "high",
                "question": (
                    "Can the operator review this soft-escalation case before "
                    "final assistive response?"
                ),
                "reason": (
                    "HITL soft gate: risk/confidence crossed hitl_escalation_threshold."
                ),
                "status": "pending",
                "response_status_raw": "pending",
                "operator": None,
                "operator_note": None,
                "source": "human_in_the_loop.soft_escalation",
            }
        )

    blocked_action_acknowledgements = build_blocked_action_acknowledgements(
        safety_result=effective_safety
    )

    task_summary = summarize_tasks(confirmation_tasks)
    status = determine_human_gate_status(
        safety_result=effective_safety,
        task_summary=task_summary,
    )

    final_response_allowed = status in {
        "human_confirmed",
        "human_confirmation_not_required",
    }

    result = {
        "stage": "human_in_the_loop_v1",
        "mode": "deterministic_human_confirmation_gate",
        "status": status,
        "hitl_status": status,
        "summary": {
            **task_summary,
            "blocked_action_acknowledgement_count": len(
                blocked_action_acknowledgements
            ),
            "safety_checker_status": safety_result.get("status"),
            "hard_hitl": hard_hitl,
            "soft_hitl": soft_hitl,
            "hitl_escalation_threshold": hitl_escalation_threshold,
        },
        "confirmation_tasks": confirmation_tasks,
        "required_confirmations": confirmation_tasks,
        "hitl_reasons": [
            str(item.get("reason"))
            for item in confirmation_tasks
            if item.get("reason")
        ],
        "blocked_action_acknowledgements": blocked_action_acknowledgements,
        "operator_decision": {
            "all_required_confirmations_resolved": task_summary["pending_count"] == 0,
            "has_rejected_confirmation": task_summary["rejected_count"] > 0,
            "final_response_allowed": final_response_allowed,
            "real_world_execution_allowed": False,
            "reason": (
                "This demo can prepare a final response after confirmations, "
                "but it never authorizes real-world emergency execution."
            ),
        },
        "requires_human_confirmation": requires_human_confirmation,
        "hitl_required": requires_human_confirmation,
        "real_world_execution_allowed": False,
        "hitl_escalation_threshold": hitl_escalation_threshold,
        "human_confirmation_received": status == "human_confirmed",
        "next_stage": determine_next_stage(status),
    }
    # Backward-compatible M3 receipt. It binds confirmation state to the
    # current Safety M2 result without treating operator free text as authority.
    from fire_agent_demo.composition.source_projection import (
        build_hitl_release_receipt,
    )

    result["hitl_release_receipt"] = build_hitl_release_receipt(
        safety_result, result
    )
    return result


class HumanInTheLoop:
    def review(
        self,
        payload: dict[str, Any],
        human_responses: dict[str, Any] | None = None,
        *,
        runtime_config: Any = None,
    ) -> dict[str, Any]:
        return run_human_in_the_loop(
            payload,
            human_responses=human_responses,
            runtime_config=runtime_config,
        )
