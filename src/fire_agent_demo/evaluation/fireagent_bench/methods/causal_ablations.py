"""Re-executed causal ablation protocol for FireAgent-Bench v1.

Each causal method runs the pipeline independently with module disable flags.
Methods that cannot be disabled in the live pipeline are marked
``not_supported_by_current_pipeline`` and excluded from causal score tables.
"""

from __future__ import annotations

import copy
from typing import Any

CAUSAL_ABLATION_METHODS: dict[str, dict[str, Any]] = {
    "causal_no_semantic_adapter": {
        "disabled_module": "semantic_adapter",
        "supported": False,
        "known_limitations": [
            "The current pipeline does not expose a clean semantic_adapter disable switch.",
            "A future causal ablation must prove semantic_adapter call_count=0 before claiming contribution.",
        ],
    },
    "causal_no_rule_evidence_layer": {
        "disabled_module": "rule_evidence_layer",
        "supported": True,
    },
    "causal_no_knowledge_evidence_layer": {
        "disabled_module": "knowledge_evidence_layer",
        "supported": True,
    },
    "causal_no_dynamic_state_layer": {
        "disabled_module": "dynamic_state_layer",
        "supported": True,
    },
    "causal_no_risk_assessment": {
        "disabled_module": "risk_assessment",
        "supported": True,  # after fix: pipeline injects ablated risk; brain does not recompute
        "known_limitations": [],
    },
    "causal_no_agent_brain": {
        "disabled_module": "agent_brain",
        "supported": True,
    },
    "causal_no_safety_checker": {
        "disabled_module": "safety_checker",
        "supported": True,
    },
    "causal_no_hitl_gate": {
        "disabled_module": "hitl_gate",
        "supported": True,
    },
}

CAUSAL_METHOD_IDS = tuple(CAUSAL_ABLATION_METHODS.keys())


def causal_method_config(method: str) -> dict[str, Any]:
    if method not in CAUSAL_ABLATION_METHODS:
        raise ValueError(f"unsupported causal ablation method: {method}")
    return dict(CAUSAL_ABLATION_METHODS[method])


def is_causal_method(method: str) -> bool:
    return method in CAUSAL_ABLATION_METHODS


def causal_result_metadata(method: str) -> dict[str, Any]:
    config = causal_method_config(method)
    if not config.get("supported"):
        return {
            "ablation_protocol": "reexecuted_causal_ablation_v1",
            "causal_claim": False,
            "reexecution": False,
            "disabled_module": config.get("disabled_module"),
            "method_status": "not_supported_by_current_pipeline",
            "known_limitations": list(config.get("known_limitations", [])),
        }
    return {
        "ablation_protocol": "reexecuted_causal_ablation_v1",
        "causal_claim": True,
        "reexecution": True,
        "disabled_module": config["disabled_module"],
        "method_status": "completed",
        "known_limitations": [],
    }


def _empty_agent_output() -> dict[str, Any]:
    return {
        "stage": "causal_ablation_agent_brain_disabled",
        "mode": "disabled",
        "llm_status": "ablated",
        "candidate_actions": [],
        "blocked_actions": [],
        "missing_confirmations": [],
        "requires_human_confirmation": True,
        "risk_level": "unknown",
        "all_risk_signals": [],
    }


def _unavailable_safety() -> dict[str, Any]:
    return {
        "status": "unavailable",
        "blocked_actions_enforced": [],
        "required_confirmations": [],
        "actions_requiring_revision": [],
        "requires_human_confirmation": True,
    }


def _unavailable_hitl() -> dict[str, Any]:
    return {
        "hitl_status": "unavailable",
        "hitl_required": True,
        "confirmation_tasks": [],
    }


def _closed_final(reason: str) -> dict[str, Any]:
    return {
        "final_status": reason,
        "final_response_allowed": False,
        "real_world_execution_allowed": False,
        "display_text": "",
        "visible_required_tools": [],
        "visible_routing_decisions": [],
        "citations": [],
    }


def apply_disabled_modules(
    payload: dict[str, Any],
    *,
    disabled_module: str,
) -> dict[str, Any]:
    """Apply causal disable flags to a freshly executed pipeline payload."""

    result = copy.deepcopy(payload)
    if disabled_module == "rule_evidence_layer":
        result["matched_rules"] = []
        rule_payload = result.get("structured_incident", {})
        if isinstance(rule_payload, dict):
            rule_payload = dict(rule_payload)
            rule_payload["matched_rules"] = []
            result["structured_incident"] = rule_payload
    elif disabled_module == "knowledge_evidence_layer":
        result["evidence_results"] = []
        result["evidence_bundles"] = []
        result["citation_audit"] = {}
        result["graph_trace_result"] = {"traces": []}
    elif disabled_module == "dynamic_state_layer":
        result["dynamic_state_results"] = {}
    elif disabled_module == "risk_assessment":
        result["risk_assessment"] = {
            "stage": "causal_ablation_disabled",
            "risk_level": "unknown",
            "all_risk_signals": [],
            "hazard_flags": [],
            "uncertainty_flags": [],
            "decision_gate": "insufficient_confidence_requires_state_refresh",
            "call_count": 0,
            "status": "ablated",
            "risk_source": "pipeline_ablated",
        }
        result["risk_assessment_disabled"] = True
    elif disabled_module == "agent_brain":
        result["agent_output"] = _empty_agent_output()
    elif disabled_module == "safety_checker":
        result["safety_result"] = _unavailable_safety()
    elif disabled_module == "hitl_gate":
        result["hitl_result"] = _unavailable_hitl()
        result["deterministic_final_response"] = _closed_final("hitl_gate_ablated")
    else:
        raise ValueError(f"unsupported disabled_module: {disabled_module}")
    result["fireagent_bench_causal_ablation"] = {
        "disabled_module": disabled_module,
        "protocol": "reexecuted_causal_ablation_v1",
    }
    return result
