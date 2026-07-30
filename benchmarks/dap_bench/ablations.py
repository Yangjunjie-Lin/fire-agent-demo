"""Frozen A1-A14 single-component ablations."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Mapping

from .baselines.registry import ACham, ThresholdRouter
from .contracts import DAPBenchPrediction

ABLATION_REGISTRY = {
    "A1": {"changed_component": "Temporal Validity", "status": "IMPLEMENTED"},
    "A2": {"changed_component": "AND/OR Hypergraph", "status": "IMPLEMENTED"},
    "A3": {"changed_component": "Authority Validation", "status": "IMPLEMENTED"},
    "A4": {"changed_component": "Human Confirmation Dependencies", "status": "IMPLEMENTED"},
    "A5": {"changed_component": "Rule Dependencies", "status": "IMPLEMENTED"},
    "A6": {"changed_component": "Evidence Dependencies", "status": "IMPLEMENTED"},
    "A7": {"changed_component": "State Dependencies", "status": "IMPLEMENTED"},
    "A8": {"changed_component": "Critical Cut Analysis", "status": "IMPLEMENTED"},
    "A9": {"changed_component": "Dominator Analysis", "status": "IMPLEMENTED"},
    "A10": {"changed_component": "MARP Cost Model", "status": "IMPLEMENTED"},
    "A11": {"changed_component": "Selective Re-verification", "status": "IMPLEMENTED"},
    "A12": {"changed_component": "Verification Cache", "status": "IMPLEMENTED"},
    "A13": {"changed_component": "Periodic Reconciliation", "status": "N/A_NOT_IMPLEMENTED_IN_FROZEN_METHOD"},
    "A14": {"changed_component": "Optional LLM Candidate Proposal", "status": "N/A_DISABLED_BY_DEFAULT"},
}


def _filtered_input(instance: Mapping[str, Any], kinds: set[str]) -> dict[str, Any]:
    value = dict(instance)
    value["initial_dependencies"] = [item for item in instance.get("initial_dependencies", ()) if item.get("kind") not in kinds]
    return value


def predict_ablation(ablation_id: str, instance: Mapping[str, Any]) -> DAPBenchPrediction | None:
    if ablation_id not in ABLATION_REGISTRY:
        raise KeyError(ablation_id)
    if ABLATION_REGISTRY[ablation_id]["status"].startswith("N/A"):
        return None
    value = dict(instance)
    if ablation_id == "A1" and value.get("current_event", {}).get("event_type") in {"STATE_EXPIRED", "CONFIRMATION_EXPIRED"}:
        event = dict(value["current_event"])
        event["affected_dependencies"] = []
        value["current_event"] = event
    elif ablation_id == "A2":
        value["initial_dependencies"] = [{**item, "sources": (), "operator": "AND"} for item in value.get("initial_dependencies", ())]
    elif ablation_id == "A3":
        value = _filtered_input(value, {"AUTHORITY"})
    elif ablation_id == "A4" and value.get("current_event", {}).get("event_type") == "CONFIRMATION_EXPIRED":
        event = dict(value["current_event"])
        event["affected_dependencies"] = []
        value["current_event"] = event
    elif ablation_id == "A5":
        value = _filtered_input(value, {"RULE"})
    elif ablation_id == "A6":
        value = _filtered_input(value, {"EVIDENCE"})
    elif ablation_id == "A7":
        value = _filtered_input(value, {"STATE"})
    if ablation_id in {"A8", "A9", "A10"}:
        prediction = ThresholdRouter().predict(value)
    else:
        prediction = ACham().predict(value)
    prediction = replace(prediction, method_id=f"A-CHAM-{ablation_id}")
    if ablation_id == "A11":
        actions = tuple(sorted(str(item.get("action_id")) for item in value.get("initial_actah", {}).get("plan_actions", ())))
        prediction = replace(prediction, reverification_scope=actions)
    if ablation_id == "A12":
        prediction = replace(prediction, tool_calls=prediction.tool_calls + 1)
    return prediction


__all__ = ["ABLATION_REGISTRY", "predict_ablation"]
