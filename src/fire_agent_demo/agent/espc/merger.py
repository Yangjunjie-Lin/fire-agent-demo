"""Attach validated ESCP output without weakening deterministic agent fields."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def merge_espc_result(agent_output: dict[str, Any], espc_result: dict[str, Any]) -> dict[str, Any]:
    merged = deepcopy(agent_output)
    merged["espc_decision"] = deepcopy(espc_result)
    merged["proof_carrying_supports"] = deepcopy(espc_result.get("proof_carrying_supports", []))
    if not espc_result.get("verification_result", {}).get("plan_valid"):
        merged["requires_human_confirmation"] = True
        merged["espc_fail_closed"] = True
    merged["real_world_execution_allowed"] = False
    return merged
