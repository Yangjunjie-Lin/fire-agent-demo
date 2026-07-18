"""Deterministic ESCP plan-validity failure classification."""

from __future__ import annotations

from typing import Any


FAILURE_REASONS = (
    "no eligible plan", "no entailing support", "missing mandatory action",
    "unsupported critical action", "stale state", "conflict", "unmet precondition",
    "unreviewed resource", "missing provenance", "invalid graph path",
    "unknown taxonomy", "missing action metadata", "overly strict binding",
    "action catalog mismatch",
)


def classify_plan_failure(payload: dict[str, Any], metrics: dict[str, Any] | None = None) -> list[str]:
    escp = payload.get("escp_result") or {}
    verification = escp.get("verification_result") or {}
    if verification.get("plan_valid"):
        return []
    reasons: set[str] = set()
    if not escp.get("selected_plan_id") or verification.get("failure_reason") == "no_eligible_scored_plan":
        reasons.add("no eligible plan")
    if verification.get("missing_mandatory_actions"):
        reasons.add("missing mandatory action")
    if verification.get("unsupported_action_ids"):
        reasons.add("unsupported critical action")
    if verification.get("stale_state_ids"):
        reasons.add("stale state")
    if verification.get("conflicting_state_ids") or (escp.get("state_conflicts") or []):
        reasons.add("conflict")
    if verification.get("unmet_preconditions") or verification.get("unconfirmed_action_ids"):
        reasons.add("unmet precondition")
    if verification.get("forbidden_action_ids"):
        reasons.add("action catalog mismatch")
    catalog = {
        str(item.get("action_id")): item for item in (payload.get("agent_output") or {}).get("action_catalog", [])
        if isinstance(item, dict) and item.get("action_id")
    }
    for support in escp.get("proof_carrying_supports", []):
        if not isinstance(support, dict):
            continue
        errors = list(map(str, support.get("verification_errors", [])))
        if "no_entailing_support" in errors or any("not_entailing" in item for item in errors):
            reasons.add("no entailing support")
        if any("unreviewed_" in item for item in errors):
            reasons.add("unreviewed resource")
        if any("provenance" in item for item in errors):
            reasons.add("missing provenance")
        if any("graph_path" in item or "broken_" in item for item in errors):
            reasons.add("invalid graph path")
        action = catalog.get(str(support.get("action_id") or ""), {})
        if action and not any(action.get(field) for field in ("title", "description", "required_evidence_topics", "preconditions")):
            reasons.add("missing action metadata")
    if metrics and metrics.get("unmapped_selected_action_ids"):
        reasons.add("unknown taxonomy")
    binding_records = escp.get("support_binding_records") or []
    if not verification.get("unsupported_action_ids") and binding_records and all(float(item.get("final_binding_score") or 0.0) < 0.4 for item in binding_records if isinstance(item, dict)):
        reasons.add("overly strict binding")
    if not reasons:
        reasons.add("no eligible plan")
    return sorted(reasons)


def build_failure_distribution(rows: list[dict[str, Any]], *, method_id: str = "4a_4b_4c") -> dict[str, Any]:
    method_rows = [item for item in rows if item.get("method_id") == method_id and item.get("method_status") == "completed"]
    invalid = [item for item in method_rows if not bool((item.get("metrics") or {}).get("plan_validity"))]
    output = []
    for reason in FAILURE_REASONS:
        matching = [item for item in invalid if reason in item.get("plan_failure_reasons", [])]
        output.append({
            "failure_reason": reason,
            "case_count": len(matching),
            "percentage": round(len(matching) / len(invalid), 6) if invalid else 0.0,
            "example_case_ids": [str(item.get("case_id")) for item in matching[:5]],
        })
    return {
        "schema_version": "escp-plan-failure-distribution-v1",
        "method_id": method_id,
        "case_count": len(method_rows),
        "invalid_case_count": len(invalid),
        "valid_case_count": len(method_rows) - len(invalid),
        "plan_validity_before": 0.476667,
        "plan_validity_after": round((len(method_rows) - len(invalid)) / len(method_rows), 6) if method_rows else None,
        "failure_distribution": output,
        "thresholds_relaxed": False,
        "paper_eligible": False,
        "real_world_execution_allowed": False,
    }


__all__ = ["FAILURE_REASONS", "build_failure_distribution", "classify_plan_failure"]
