"""Attach validated ESCP output without weakening deterministic agent fields."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def merge_escp_result(agent_output: dict[str, Any], escp_result: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(agent_output)
    upstream = deepcopy(agent_output.get("candidate_actions", []))
    verified = bool(escp_result.get("verification_result", {}).get("plan_valid"))
    selected = deepcopy(escp_result.get("selected_actions", [])) if verified else []
    merged["escp_decision"] = deepcopy(escp_result)
    merged["proof_carrying_supports"] = deepcopy(escp_result.get("proof_carrying_supports", []))
    merged["upstream_candidate_actions"] = upstream
    merged["escp_selected_actions"] = selected
    # This is the authoritative field consumed by the deterministic Safety Checker.
    merged["candidate_actions"] = selected
    merged["escp_fail_closed"] = not verified
    if not verified:
        merged["requires_human_confirmation"] = True
    merged["real_world_execution_allowed"] = False
    return merged
