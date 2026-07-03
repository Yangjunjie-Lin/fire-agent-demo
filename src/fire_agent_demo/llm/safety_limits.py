from __future__ import annotations

from typing import Any


LLM_SAFETY_LIMITS: dict[str, Any] = {
    "role": "reasoning_and_briefing_layer",
    "allowed_generated_fields": ["llm_analysis"],
    "read_only_inputs": [
        "structured_incident",
        "rule_matches",
        "evidence_results",
        "tool_results",
        "risk_assessment",
    ],
    "protected_outputs": [
        "candidate_actions",
        "blocked_actions",
        "missing_confirmations",
        "safety_checker",
        "human_in_the_loop",
        "final_response_gate",
    ],
    "protected_identifiers": [
        "rule_id",
        "chunk_id",
        "source_id",
        "source_chunk_id",
        "triple_id",
    ],
    "non_bypassable_gates": [
        "safety_checker",
        "human_in_the_loop",
    ],
    "can_authorize_final_response": False,
    "can_authorize_real_world_action": False,
}


def get_llm_safety_limits() -> dict[str, Any]:
    return dict(LLM_SAFETY_LIMITS)
