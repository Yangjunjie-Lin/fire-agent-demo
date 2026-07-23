from __future__ import annotations

"""N/A-aware deterministic scoring for assurance-literature traces."""

from typing import Any, Mapping


CAPABILITIES = (
    "Dependency Representation", "Alternative Support", "Conflict Handling",
    "Temporal Validity", "Authority Validation", "Action/Plan Structure",
    "Certificate Lifecycle", "Invalidation Propagation", "No-Stale-Plan Prevention",
    "Mode Selection", "Local Repair", "Global Replanning", "Assurance Restoration",
    "HITL Semantics", "Selective Reverification", "Proof Reuse", "Release Control",
)
CAPABILITY_WEIGHTS = {
    "NATIVE": 1.0,
    "ADAPTED": 0.75,
    "PARTIAL": 0.5,
    "NOT_IMPLEMENTED": 0.0,
}
LIFECYCLE_WEIGHTS = {
    "Dependency and Belief Maintenance": 0.15,
    "Temporal and Authority": 0.10,
    "Impact and Invalidation": 0.15,
    "Response/Mode Selection": 0.10,
    "Plan Repair": 0.15,
    "Verification/Proof Reuse": 0.15,
    "Safety and Release": 0.15,
    "Semantic Output": 0.05,
}
COMPONENT_CAPABILITIES = {
    "Dependency and Belief Maintenance": ("Dependency Representation", "Alternative Support", "Conflict Handling"),
    "Temporal and Authority": ("Temporal Validity", "Authority Validation"),
    "Impact and Invalidation": ("Action/Plan Structure", "Invalidation Propagation", "No-Stale-Plan Prevention"),
    "Response/Mode Selection": ("Mode Selection",),
    "Plan Repair": ("Local Repair", "Global Replanning", "Assurance Restoration"),
    "Verification/Proof Reuse": ("Selective Reverification", "Proof Reuse"),
    "Safety and Release": ("Certificate Lifecycle", "HITL Semantics", "Release Control"),
}
TOY_COMPONENTS = {
    "generic_tms": ("Dependency and Belief Maintenance", "Impact and Invalidation"),
    "generic_atms": ("Dependency and Belief Maintenance",),
    "action_atms": ("Dependency and Belief Maintenance", "Impact and Invalidation"),
    "priar_validation_repair": ("Impact and Invalidation", "Plan Repair"),
    "optimal_stable_plan_repair": ("Plan Repair",),
    "entrust_dynamic_assurance_case": ("Dependency and Belief Maintenance", "Plan Repair"),
    "blackbox_simplex_rta": ("Response/Mode Selection", "Safety and Release"),
    "incremental_proof_reuse": ("Verification/Proof Reuse",),
    "verification_aware_planner": ("Dependency and Belief Maintenance", "Verification/Proof Reuse"),
}


def capability_coverage_ratio(coverage: Mapping[str, Mapping[str, Any]]) -> float:
    if set(coverage) != set(CAPABILITIES):
        raise ValueError("capability matrix must contain exactly the frozen 17 capabilities")
    numerator = 0.0
    denominator = 0
    for name in CAPABILITIES:
        item = coverage[name]
        status = str(item.get("status") or "")
        if status == "NOT_APPLICABLE":
            if not str(item.get("reason") or "").strip():
                raise ValueError(f"NOT_APPLICABLE requires documented justification: {name}")
            continue
        if status not in CAPABILITY_WEIGHTS:
            raise ValueError(f"unknown capability status for {name}: {status}")
        numerator += CAPABILITY_WEIGHTS[status]
        denominator += 1
    return numerator / denominator if denominator else 0.0


def score_paper_toy(method_id: str, trace: Mapping[str, Any]) -> tuple[float | None, str]:
    case_id = str(trace.get("case_id") or "")
    response = trace.get("selected_response") or {}
    verification = trace.get("verification_result") or {}
    runtime = trace.get("runtime_statistics") or {}
    repaired = trace.get("repaired_plan") or {}
    checks: dict[str, tuple[str, Any]] = {
        "generic_tms": ("belief_retraction", "alarm" in set(trace.get("invalidated_nodes") or []) and "evacuate" in set(trace.get("invalidated_nodes") or [])),
        "generic_atms": ("alternative_atms_support", len([item for item in trace.get("support_paths") or [] if item.get("node") == "safe"]) == 2),
        "action_atms": ("action_context_merge", int(runtime.get("action_count") or 0) == 2),
        "priar_validation_repair": ("priar_validation_change", "s2" in set(trace.get("invalidated_nodes") or []) and "s3" in set(repaired.get("restored_steps") or [])),
        "optimal_stable_plan_repair": ("stable_distance_repair", verification.get("status") == "optimal" and verification.get("distance") == 2),
        "entrust_dynamic_assurance_case": ("entrust_runtime_refresh", verification.get("status") == "invalid" and "r2" in set(trace.get("invalidated_nodes") or [])),
        "blackbox_simplex_rta": ("simplex_switch", response.get("switched") is True and response.get("controller") == "baseline_safe"),
        "incremental_proof_reuse": ("proof_prefix_reuse", verification.get("resume_index") == 1 and len(verification.get("changed_region") or []) == 1),
        "verification_aware_planner": ("verification_planner", verification.get("status") == "passed" and int(runtime.get("subtask_count") or 0) == 2),
    }
    expected_case, passed = checks.get(method_id, ("", None))
    if case_id != expected_case:
        return None, "NOT_APPLICABLE_TO_THIS_TOY"
    return (1.0 if passed else 0.0), ("MATCH" if passed else "MISMATCH")


def component_scores(
    method_id: str,
    coverage: Mapping[str, Mapping[str, Any]],
    *,
    paper_toy_score: float | None,
    semantic_output_score: float | None = None,
) -> dict[str, dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = {}
    toy_components = set(TOY_COMPONENTS.get(method_id, ()))
    for component, capabilities in COMPONENT_CAPABILITIES.items():
        statuses = [str(coverage[name]["status"]) for name in capabilities]
        supported = any(status in {"NATIVE", "ADAPTED", "PARTIAL"} for status in statuses)
        if not supported:
            rows[component] = {"score": 0.0, "status": "NOT_IMPLEMENTED", "evidence": None}
        elif component in toy_components and paper_toy_score is not None:
            rows[component] = {"score": paper_toy_score, "status": "TOY_FIXTURE_ONLY", "evidence": "paper_native_structural_fixture"}
        else:
            rows[component] = {"score": None, "status": "NOT_ASSESSED", "evidence": None}
    rows["Semantic Output"] = {
        "score": semantic_output_score,
        "status": "OBSERVED" if semantic_output_score is not None else "NOT_RUN",
        "evidence": "DeepEval" if semantic_output_score is not None else None,
    }
    return rows


def score_method(
    method_id: str,
    coverage: Mapping[str, Mapping[str, Any]],
    *,
    paper_toy_score: float | None,
    semantic_output_score: float | None = None,
) -> dict[str, Any]:
    coverage_ratio = capability_coverage_ratio(coverage)
    components = component_scores(
        method_id,
        coverage,
        paper_toy_score=paper_toy_score,
        semantic_output_score=semantic_output_score,
    )
    observed_supported = [
        float(item["score"])
        for item in components.values()
        if item["score"] is not None and item["status"] not in {"NOT_IMPLEMENTED", "NOT_RUN"}
    ]
    supported_quality = sum(observed_supported) / len(observed_supported) if observed_supported else None
    all_components_complete = all(item["score"] is not None for item in components.values())
    full_lifecycle = (
        sum(float(components[name]["score"]) * weight for name, weight in LIFECYCLE_WEIGHTS.items())
        if all_components_complete
        else None
    )
    adjusted = None if supported_quality is None else supported_quality * coverage_ratio
    return {
        "method_id": method_id,
        "semantic_output_score": semantic_output_score,
        "supported_capability_quality": supported_quality,
        "supported_capability_quality_status": "TOY_FIXTURE_ONLY" if supported_quality is not None else "NOT_ASSESSED",
        "capability_coverage": coverage_ratio,
        "full_lifecycle_score": full_lifecycle,
        "full_lifecycle_status": "COMPLETE" if full_lifecycle is not None else "INCOMPLETE_EVIDENCE",
        "coverage_adjusted_research_score": adjusted,
        "coverage_adjusted_status": "DEVELOPMENT_TOY_ONLY" if adjusted is not None else "NOT_ASSESSED",
        "eligibility": "NOT_ELIGIBLE_FORMAL_RANKING",
        "rank": None,
        "components": components,
    }

