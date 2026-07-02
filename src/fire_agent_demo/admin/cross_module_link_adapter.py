from __future__ import annotations

from pathlib import Path
from typing import Any


MAX_SCENARIO_PREVIEW_CHARS = 120
RUNTIME_AUDIT_LOG_NAME = "admin_audit_log.jsonl"
RUNTIME_INCIDENT_LOG_NAME = "admin_incidents.jsonl"
LINK_WARNING = "This is an admin workflow link only. It does not validate real-world incident facts."


def safe_relative_path(repo_root: Path, path: Path) -> str:
    root = repo_root.resolve()
    resolved = path.resolve()
    try:
        return resolved.relative_to(root).as_posix()
    except ValueError:
        return str(path)


def count_jsonl_records(path: Path) -> int:
    if not path.exists() or not path.is_file():
        return 0

    count = 0
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                count += 1
    return count


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _bounded_preview(text: str, *, max_chars: int = MAX_SCENARIO_PREVIEW_CHARS) -> tuple[str, bool]:
    if max_chars <= 3:
        return "." * max_chars, True
    preview_chars = min(max(len(text) - 1, 0), max_chars - 3)
    if preview_chars <= 0:
        return "...", True
    return f"{text[:preview_chars]}...", True


def _build_session_summary(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "operator_name": session.get("operator_name"),
        "session_id_present": bool(session.get("session_id")),
        "authenticated": bool(session.get("authenticated")),
        "demo_mode": bool(session.get("demo_mode")),
        "research_demo_only": bool(session.get("research_demo_only")),
        "real_world_execution_allowed": False,
    }


def _build_latest_scenario_summary(latest_scenario: str | None) -> dict[str, Any]:
    if not latest_scenario:
        return {"available": False}
    preview, truncated = _bounded_preview(latest_scenario)
    return {
        "available": True,
        "scenario_length": len(latest_scenario),
        "scenario_preview": preview,
        "truncated": truncated,
    }


def _build_latest_context_summary(latest_context: dict[str, Any] | None) -> dict[str, Any]:
    if not latest_context:
        return {"available": False}

    run_summary = _as_dict(latest_context.get("run_summary"))
    risk_assessment = _as_dict(latest_context.get("risk_assessment"))
    hitl_result = _as_dict(latest_context.get("hitl_result"))
    safety_result = _as_dict(latest_context.get("safety_result"))
    deterministic_final_response = _as_dict(latest_context.get("deterministic_final_response"))
    agent_output = _as_dict(latest_context.get("agent_output"))
    citation_audit = _as_dict(latest_context.get("citation_audit"))

    evidence_bundles = _as_list(latest_context.get("evidence_bundles"))
    evidence_bundle_count = len(evidence_bundles)
    if evidence_bundle_count == 0 and isinstance(run_summary.get("evidence_bundle_count"), int):
        evidence_bundle_count = run_summary["evidence_bundle_count"]

    return {
        "available": True,
        "stage": latest_context.get("stage"),
        "run_status": run_summary.get("status"),
        "risk_level": risk_assessment.get("risk_level"),
        "decision_gate": risk_assessment.get("decision_gate"),
        "hitl_status": hitl_result.get("status") or run_summary.get("hitl_status"),
        "safety_status": safety_result.get("status"),
        "final_status": deterministic_final_response.get("final_status") or run_summary.get("final_status"),
        "final_response_allowed": deterministic_final_response.get("final_response_allowed")
        if "final_response_allowed" in deterministic_final_response
        else run_summary.get("final_response_allowed"),
        "matched_rule_count": len(_as_list(latest_context.get("matched_rules"))),
        "evidence_result_count": len(_as_list(latest_context.get("evidence_results"))),
        "evidence_bundle_count": evidence_bundle_count,
        "candidate_action_count": len(_as_list(agent_output.get("candidate_actions"))),
        "blocked_action_count": len(_as_list(agent_output.get("blocked_actions"))),
        "citation_coverage": citation_audit.get("citation_coverage")
        if "citation_coverage" in citation_audit
        else run_summary.get("citation_coverage"),
        "dynamic_state_present": bool(latest_context.get("dynamic_state_results")),
    }


def _build_latest_record_summary(latest_record: dict[str, Any] | None) -> dict[str, Any]:
    if not latest_record:
        return {"available": False}

    return {
        "available": True,
        "incident_id": latest_record.get("incident_id"),
        "status": latest_record.get("status"),
        "risk_level": latest_record.get("risk_level"),
        "hitl_status": latest_record.get("hitl_status"),
        "final_status": latest_record.get("final_status"),
        "final_response_allowed": latest_record.get("final_response_allowed"),
        "evidence_bundle_count": latest_record.get("evidence_bundle_count"),
        "approval_boundary_present": bool(latest_record.get("approval_boundary")),
        "real_world_execution_allowed": False,
    }


def _build_runtime_reference_summary(repo_root: Path, runtime_dir: Path) -> dict[str, Any]:
    audit_log = runtime_dir / RUNTIME_AUDIT_LOG_NAME
    incident_log = runtime_dir / RUNTIME_INCIDENT_LOG_NAME
    return {
        "runtime_dir": safe_relative_path(repo_root, runtime_dir),
        "audit_log_exists": audit_log.exists(),
        "incident_log_exists": incident_log.exists(),
        "audit_log_record_count": count_jsonl_records(audit_log),
        "incident_log_record_count": count_jsonl_records(incident_log),
    }


def _link_status(
    *,
    latest_scenario: str | None,
    latest_context: dict[str, Any] | None,
    latest_record: dict[str, Any] | None,
) -> str:
    if latest_record is not None:
        return "incident_record_available"
    if latest_context is not None:
        return "context_available"
    if latest_scenario:
        return "scenario_input_available"
    return "no_online_context"


def build_online_data_browser_link(
    *,
    repo_root: Path,
    runtime_dir: Path,
    session: dict[str, Any],
    latest_scenario: str | None,
    latest_context: dict[str, Any] | None,
    latest_record: dict[str, Any] | None,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    runtime_dir = runtime_dir.resolve()
    return {
        "stage": "admin_online_data_browser_link_v1",
        "link_type": "online_incident_flow_to_data_browser",
        "read_only": True,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "raw_assets_modified": False,
        "interim_assets_modified": False,
        "runtime_records_modified": False,
        "link_status": _link_status(
            latest_scenario=latest_scenario,
            latest_context=latest_context,
            latest_record=latest_record,
        ),
        "session_summary": _build_session_summary(session),
        "latest_scenario_summary": _build_latest_scenario_summary(latest_scenario),
        "latest_context_summary": _build_latest_context_summary(latest_context),
        "latest_record_summary": _build_latest_record_summary(latest_record),
        "runtime_reference_summary": _build_runtime_reference_summary(repo_root, runtime_dir),
        "warnings": [LINK_WARNING],
    }
