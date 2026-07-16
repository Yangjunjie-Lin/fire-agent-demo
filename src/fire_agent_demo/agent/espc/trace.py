"""Sanitized ESCP trace construction (no chain-of-thought)."""

from __future__ import annotations

from typing import Any


def build_espc_trace(result: dict[str, Any], retrieval_policy: dict[str, Any]) -> dict[str, Any]:
    return {"schema_version": "espc-trace-v1", "selected_plan_id": result.get("selected_plan_id"), "selected_action_ids": [item.get("action_id") for item in result.get("selected_actions", [])], "support_path_ids": [item.get("support_path_id") for item in result.get("proof_carrying_supports", [])], "verification_result": result.get("verification_result"), "retrieval_policy": retrieval_policy, "revision_count": result.get("revision_count", 0), "chain_of_thought_stored": False, "real_world_execution_allowed": False}
