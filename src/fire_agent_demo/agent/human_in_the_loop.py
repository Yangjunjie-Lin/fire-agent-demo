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
        return "agent_brain_revision"

    if status == "rejected_or_needs_revision":
        return "agent_brain_revision"

    if status == "awaiting_human_confirmation":
        return "operator_review"

    if status in {"human_confirmed", "human_confirmation_not_required"}:
        return "final_response_composer"

    return "operator_review"


def run_human_in_the_loop(
    payload: dict[str, Any],
    human_responses: dict[str, Any] | None = None,
) -> dict[str, Any]:
    safety_result = _unwrap_safety_result(payload)

    confirmation_tasks = build_confirmation_tasks(
        safety_result=safety_result,
        human_responses=human_responses,
    )
    blocked_action_acknowledgements = build_blocked_action_acknowledgements(
        safety_result=safety_result
    )

    task_summary = summarize_tasks(confirmation_tasks)
    status = determine_human_gate_status(
        safety_result=safety_result,
        task_summary=task_summary,
    )

    final_response_allowed = status in {
        "human_confirmed",
        "human_confirmation_not_required",
    }

    return {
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
        "requires_human_confirmation": bool(
            safety_result.get("requires_human_confirmation")
        ),
        "hitl_required": bool(
            safety_result.get("requires_human_confirmation")
        ),
        "human_confirmation_received": status == "human_confirmed",
        "next_stage": determine_next_stage(status),
    }


class HumanInTheLoop:
    def review(
        self,
        payload: dict[str, Any],
        human_responses: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return run_human_in_the_loop(payload, human_responses=human_responses)
