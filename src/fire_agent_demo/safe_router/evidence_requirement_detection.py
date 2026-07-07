from __future__ import annotations

from typing import Any


def detect_evidence_requirements(raw_text: str, risk_profile: dict[str, Any], normalized_incident: dict[str, Any]) -> dict[str, Any]:
    features = dict(risk_profile.get("features", {}))
    features["dynamic_state_needed"] = False
    features["evidence_needed"] = False
    features["evidence_mode"] = "helpful_optional"
    return {
        "stage": "safe_router_evidence_requirement_detection_v1",
        "features": features,
        "evidence_needed": False,
        "dynamic_state_needed": False,
        "evidence_mode": "helpful_optional",
        "required_evidence": [],
        "minimum_required_modules": [],
        "missing_information": [],
        "evidence_sufficiency_before_retrieval": "not_required_or_optional",
        "policy_reason": "placeholder",
    }
