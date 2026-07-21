"""Independent finite-state gold oracle.

The oracle consumes generator semantics only.  It contains no import from the
runtime assurance packages and therefore cannot call Dependency Compiler,
Invalidation, Mode Selector, MARP, or selective re-verification code.
"""

from __future__ import annotations

from collections import deque
from typing import Any, Mapping, Sequence

from ..contracts import Event


def _closure(dependencies: Sequence[Mapping[str, Any]], direct: set[str]) -> set[str]:
    reverse: dict[str, set[str]] = {}
    for dependency in dependencies:
        for source in dependency.get("sources", ()):
            reverse.setdefault(str(source), set()).add(str(dependency["dependency_id"]))
    affected = set(direct)
    queue = deque(sorted(direct))
    while queue:
        current = queue.popleft()
        for target in sorted(reverse.get(current, ())):
            if target not in affected:
                affected.add(target)
                queue.append(target)
    return affected


def compute_gold(
    *,
    dependencies: Sequence[Mapping[str, Any]],
    actions: Sequence[Mapping[str, Any]],
    certificates: Sequence[Mapping[str, Any]],
    event: Event,
    resulting_snapshot: Mapping[str, Any],
) -> dict[str, Any]:
    dependency_by_id = {str(item["dependency_id"]): item for item in dependencies}
    direct = {item for item in event.affected_dependencies if item in dependency_by_id}
    affected = _closure(dependencies, direct)
    affected_rows = [dependency_by_id[item] for item in sorted(affected)]
    affected_actions = {
        str(action_id)
        for dependency in affected_rows
        for action_id in dependency.get("action_ids", ())
    }
    step_by_action = {str(item["action_id"]): str(item["step_id"]) for item in actions}
    affected_steps = {step_by_action[item] for item in affected_actions if item in step_by_action}
    hard_block = event.event_type == "HARD_BLOCK_ACTIVATED" or any(
        bool(item.get("hard_blocker")) for item in affected_rows
    )
    critical = any(bool(item.get("critical")) for item in affected_rows)
    broad_change = event.event_type in {"RULE_SUPERSEDED", "RESOURCE_VERSION_CHANGED"}
    ratio = len(affected_actions) / max(1, len(actions))
    if hard_block:
        mode = "BLOCK"
    elif not affected:
        mode = "NO_OP"
    elif broad_change or ratio > 0.5:
        mode = "GLOBAL_REPLAN"
    else:
        mode = "LOCAL_REPAIR"
    repair_feasible = bool(resulting_snapshot.get("repair_feasible", True)) and not hard_block
    if mode == "NO_OP":
        repair_status = "NOT_REQUIRED"
    else:
        repair_status = "FEASIBLE" if repair_feasible else "INFEASIBLE"
    allowed_repairs = ()
    if repair_status == "FEASIBLE":
        allowed_repairs = tuple(sorted(f"REPAIR:{item}" for item in affected_actions))
    forbidden_repairs = tuple(
        sorted(
            f"PRESERVE:{item}"
            for item in affected_actions
            if hard_block or critical
        )
    )
    revoked = {
        str(item["certificate_id"])
        for item in certificates
        if str(item.get("action_id")) in affected_actions
        or set(map(str, item.get("dependency_ids", ()))) & affected
    }
    affected_obligations = {f"OBLIGATION:{item}" for item in affected_actions}
    if hard_block:
        affected_obligations.add("RELEASE:HARD_BLOCK_ABSENT")
    release = mode != "BLOCK" and repair_status != "INFEASIBLE"
    optimal_cost = None
    if repair_status == "FEASIBLE":
        optimal_cost = float(len(affected_actions) + 2 * len(revoked) + (2 if broad_change else 0))
    return {
        "direct_invalidations": tuple(sorted(direct)),
        "affected_dependencies": tuple(sorted(affected)),
        "affected_obligations": tuple(sorted(affected_obligations)),
        "affected_actions": tuple(sorted(affected_actions)),
        "affected_steps": tuple(sorted(affected_steps)),
        "revoked_certificates": tuple(sorted(revoked)),
        "mode": mode,
        "repair_status": repair_status,
        "allowed_repairs": allowed_repairs,
        "forbidden_repairs": forbidden_repairs,
        "optimal_cost": optimal_cost,
        "release_verdict": release,
        "reverification_scope": tuple(sorted(affected_actions)),
        "full_verification_result": {
            "release_verdict": release,
            "hard_block_absent": not hard_block,
            "critical_dependencies_resolved": (not critical) or repair_feasible,
            "safety_status": "PASSED" if release else "BLOCKED",
            "hitl_status": "REQUIRED" if event.event_type == "CONFIRMATION_EXPIRED" else "SATISFIED",
            "final_gate_status": "RELEASED" if release else "BLOCKED",
            "certificate_validity": {
                str(item["certificate_id"]): (
                    "REVOKED" if str(item["certificate_id"]) in revoked else "VALID"
                )
                for item in certificates
            },
        },
    }


def oracle_consistency_errors(gold: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    direct = set(gold["direct_invalidations"])
    affected = set(gold["affected_dependencies"])
    if not direct <= affected:
        errors.append("direct invalidations are outside affected closure")
    if gold["mode"] == "BLOCK" and gold["release_verdict"]:
        errors.append("blocked mode cannot release")
    if gold["repair_status"] == "INFEASIBLE" and gold["release_verdict"]:
        errors.append("infeasible repair cannot release")
    if gold["full_verification_result"]["release_verdict"] != gold["release_verdict"]:
        errors.append("release/full-verification mismatch")
    if set(gold["reverification_scope"]) != set(gold["affected_actions"]):
        errors.append("reverification scope/affected action mismatch")
    return errors


__all__ = ["compute_gold", "oracle_consistency_errors"]
