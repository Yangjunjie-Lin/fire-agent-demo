"""Deterministic uncertainty extraction for ESCP traces."""

from __future__ import annotations

from typing import Any


def collect_uncertainties(agent_output: dict[str, Any], verification: dict[str, Any]) -> list[dict[str, Any]]:
    result = [{"uncertainty_type": "agent_reported", "description": str(item), "authoritative": False} for item in agent_output.get("uncertainty_flags", [])]
    for key in ("unsupported_action_ids", "stale_state_ids", "conflicting_state_ids", "unmet_preconditions"):
        for item in verification.get(key, []):
            result.append({"uncertainty_type": key, "description": str(item), "authoritative": True})
    return result
