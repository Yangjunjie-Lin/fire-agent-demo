from __future__ import annotations

import argparse
import getpass
import hashlib
import importlib.util
import json
import sys
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.resource_admin.adapters.cross_module_link_adapter import (
    build_offline_data_browser_link,
    build_offline_evaluation_link,
    build_online_data_browser_link,
    build_online_evaluation_link,
)
from fire_agent_demo.control_planes.resource_admin.adapters.data_browser_adapter import build_data_asset_summary
from fire_agent_demo.control_planes.resource_admin.adapters.evaluation_adapter import build_evaluation_preview
from fire_agent_demo.control_planes.resource_admin.adapters.full_system_walkthrough_adapter import build_full_system_walkthrough_summary
from fire_agent_demo.control_planes.resource_admin.adapters.offline_knowledge_adapter import build_offline_knowledge_dry_run
from fire_agent_demo.control_planes.resource_admin.adapters.versioned_evaluation_summary_adapter import build_versioned_evaluation_summary

RUNTIME_DIR = REPO_ROOT / "data" / "runtime"
ADMIN_INCIDENTS_PATH = RUNTIME_DIR / "admin_incidents.jsonl"
ADMIN_AUDIT_LOG_PATH = RUNTIME_DIR / "admin_audit_log.jsonl"
INTEGRATED_WALKTHROUGH_PATH = (
    REPO_ROOT / "scripts" / "demo" / "40_demo_integrated_prototype_walkthrough.py"
)
DEFAULT_FULL_SYSTEM_SCENARIO = (
    "\u8d2d\u7269\u4e2d\u5fc3\u4e09\u697c\u7535\u6c14\u95f4\u8d77\u706b\uff0c"
    "\u6d53\u70df\u8f83\u5927\uff0c\u7591\u4f3c\u6709\u4eba\u88ab\u56f0\u3002"
)
DEMO_PASSWORD_SHA256 = hashlib.sha256("demo-admin".encode("utf-8")).hexdigest()
DEMO_APPROVAL_BOUNDARY = (
    "This approval is for demo workflow state only. It does not confirm "
    "real-world field facts. It does not authorize emergency execution. / "
    "该审批仅用于研究 demo 的流程状态流转，不代表真实现场事实已确认，不授权任何真实世界应急执行。"
)
CONFIRMED_HITL_STATUSES = {"human_confirmed", "human_confirmation_not_required"}
CAPABILITY_STATUSES = (
    "connected",
    "partial_connected",
    "connected_cross_cutting",
    "preview_only",
    "optional_disabled_by_default",
    "disabled_by_design",
    "not_yet_integrated",
)
CAPABILITY_RESULT_STATUSES = (
    "completed",
    "preview_only",
    "skipped",
    "disabled",
    "forbidden",
    "failed",
)
CAPABILITY_MODES = (
    "run",
    "read_only",
    "preview",
    "dry_run",
    "off",
    "forbidden",
    "deferred",
)
CAPABILITY_REASONS = (
    "enabled_by_default",
    "selected_by_user",
    "preview_only",
    "read_only",
    "dry_run_only",
    "optional_disabled_by_default",
    "disabled_by_design",
    "not_yet_integrated",
    "safety_boundary",
)
OPERATION_RISK_LEVELS = ("low", "medium", "high", "forbidden")


@dataclass
class AdminSession:
    operator_name: str
    session_id: str
    authenticated: bool
    created_at: str
    demo_mode: bool = True
    research_demo_only: bool = True
    real_world_execution_allowed: bool = False
    allow_llm: bool = False
    allow_persist: bool = False
    automatic_ingestion_performed: bool = False
    processed_assets_modified: bool = False


@dataclass
class AdminAuditRecord:
    audit_id: str
    timestamp: str
    operator_name: str
    session_id: str
    action: str
    target_type: str
    target_id: str | None
    result: str
    demo_mode: bool
    real_world_execution_allowed: bool
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class AdminIncidentRecord:
    incident_id: str
    operator_name: str
    created_at: str
    scenario_text: str
    status: str
    risk_level: str | None
    hitl_status: str | None
    final_status: str | None
    final_response_allowed: bool | None
    evidence_bundle_count: int
    real_world_execution_allowed: bool
    research_demo_only: bool
    demo_mode: bool
    allow_llm: bool
    allow_persist: bool
    automatic_ingestion_performed: bool
    processed_assets_modified: bool
    approval_boundary: str
    run_summary: dict[str, Any] = field(default_factory=dict)
    context_snapshot: dict[str, Any] = field(default_factory=dict)


@dataclass
class AdminLifecycleResult:
    stage: str
    research_demo_only: bool
    demo_mode: bool
    real_world_execution_allowed: bool
    allow_llm: bool
    allow_persist: bool
    automatic_ingestion_performed: bool
    processed_assets_modified: bool
    session: dict[str, Any]
    incident_record: dict[str, Any]
    audit_records: list[dict[str, Any]]
    runtime_records_written: bool
    runtime_dir: str


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def json_default(value: Any) -> str:
    return str(value)


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def ensure_runtime_dir(runtime_dir: Path) -> None:
    runtime_dir.mkdir(parents=True, exist_ok=True)


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    ensure_runtime_dir(path.parent)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(payload, ensure_ascii=False, default=json_default) + "\n")


def read_jsonl(path: Path, *, limit: int = 20) -> list[dict[str, Any]]:
    if not path.exists():
        return []

    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))

    return rows[-limit:]


def load_integrated_walkthrough_module():
    if not INTEGRATED_WALKTHROUGH_PATH.exists():
        raise FileNotFoundError(f"Integrated walkthrough script not found: {INTEGRATED_WALKTHROUGH_PATH}")

    spec = importlib.util.spec_from_file_location(
        "admin_integrated_prototype_walkthrough",
        INTEGRATED_WALKTHROUGH_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def build_admin_context_from_run_scenario_pipeline(
    scenario_text: str,
    *,
    image: str | None = None,
    vision_config: str | None = None,
) -> dict[str, Any]:
    from fire_agent_demo.shared.config import load_runtime_config
    from fire_agent_demo.runtime.pipeline import PipelineSupervisor, ScenarioRequest
    from fire_agent_demo.shared.resources import load_resource_bundle

    context = PipelineSupervisor().run(
        ScenarioRequest(
            scenario=scenario_text,
            media=(
                [
                    {
                        "media_id": "admin_image_001",
                        "media_type": "image",
                        "source_type": "local_path",
                        "path": image,
                    }
                ]
                if image
                else None
            ),
            vision_config=vision_config,
            agent_brain_mode="deterministic",
            resource_bundle=load_resource_bundle(),
            runtime_config=load_runtime_config(),
        )
    )
    risk = as_dict(context.get("risk_assessment"))
    hitl = as_dict(context.get("hitl_result"))
    final = as_dict(context.get("deterministic_final_response"))
    timing = as_dict(context.get("timing"))
    run_summary = {
        "status": "completed",
        "risk_level": risk.get("risk_level"),
        "decision_gate": risk.get("decision_gate"),
        "hitl_status": hitl.get("status") or hitl.get("hitl_status"),
        "final_status": final.get("final_status"),
        "final_response_allowed": final.get("final_response_allowed"),
        "evidence_bundle_count": len(as_list(context.get("evidence_bundles"))),
        "matched_rule_count": len(as_list(context.get("matched_rules"))),
        "evidence_count": len(as_list(context.get("evidence_results"))),
        "citation_coverage": as_dict(context.get("citation_audit")).get("citation_coverage"),
        "end_to_end_latency_ms": timing.get("end_to_end_latency_ms"),
    }
    return {
        **context,
        "stage": "admin_integrated_walkthrough_via_run_scenario_v1",
        "status": "completed",
        "run_summary": run_summary,
        "final_display": final.get("display_text"),
        "admin_entrypoint": "scripts/admin/01_admin_control_panel_v2.py",
        "canonical_scenario_entrypoint": "scripts/run_scenario.py",
        "integrated_walkthrough_fallback_used": True,
        "integrated_walkthrough_fallback_reason": "legacy integrated walkthrough script not present",
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "image_observation": {
            "selected": bool(image),
            "research_only": True,
            "no_real_world_alerting": True,
        },
    }


def check_demo_password(admin_password: str) -> bool:
    return hashlib.sha256(admin_password.encode("utf-8")).hexdigest() == DEMO_PASSWORD_SHA256


def create_demo_session(operator_name: str, admin_password: str) -> AdminSession:
    authenticated = bool(operator_name.strip()) and check_demo_password(admin_password)
    return AdminSession(
        operator_name=operator_name.strip() or "unknown_operator",
        session_id=f"admin-session-{uuid.uuid4().hex[:12]}",
        authenticated=authenticated,
        created_at=utc_now(),
    )


def build_audit_record(
    session: AdminSession,
    *,
    action: str,
    target_type: str,
    target_id: str | None = None,
    result: str = "completed",
    details: dict[str, Any] | None = None,
) -> AdminAuditRecord:
    return AdminAuditRecord(
        audit_id=f"audit-{uuid.uuid4().hex[:12]}",
        timestamp=utc_now(),
        operator_name=session.operator_name,
        session_id=session.session_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        result=result,
        demo_mode=session.demo_mode,
        real_world_execution_allowed=False,
        details={
            "research_demo_only": True,
            "allow_llm": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
            **(details or {}),
        },
    )


def maybe_write_audit(
    audit_record: AdminAuditRecord,
    *,
    runtime_dir: Path = RUNTIME_DIR,
    write_runtime_records: bool = True,
) -> None:
    if write_runtime_records:
        append_jsonl(runtime_dir / ADMIN_AUDIT_LOG_PATH.name, asdict(audit_record))


def extract_risk_level(context: dict[str, Any]) -> str | None:
    risk = context.get("risk_assessment") if isinstance(context, dict) else None
    if not isinstance(risk, dict):
        return None
    return (
        risk.get("risk_level")
        or risk.get("risk_band")
        or risk.get("severity")
        or risk.get("decision_gate")
    )


def build_context_snapshot(context: dict[str, Any]) -> dict[str, Any]:
    return {
        "structured_incident": context.get("structured_incident"),
        "matched_rule_count": len(context.get("matched_rules") or []),
        "evidence_result_count": len(context.get("evidence_results") or []),
        "dynamic_state_keys": sorted((context.get("dynamic_state_results") or {}).keys()),
        "risk_assessment": context.get("risk_assessment"),
        "agent_output": context.get("agent_output"),
        "citation_audit": context.get("citation_audit"),
        "safety_result": context.get("safety_result"),
        "hitl_result": context.get("hitl_result"),
        "final_display": context.get("final_display"),
    }


def validate_capability_fields(*, status: str, mode: str, reason: str, operation_risk: str) -> None:
    if status not in CAPABILITY_STATUSES:
        raise ValueError(f"Invalid capability status: {status}")
    if mode not in CAPABILITY_MODES:
        raise ValueError(f"Invalid capability mode: {mode}")
    if reason not in CAPABILITY_REASONS:
        raise ValueError(f"Invalid capability reason: {reason}")
    if operation_risk not in OPERATION_RISK_LEVELS:
        raise ValueError(f"Invalid operation risk: {operation_risk}")


def validate_capability_result_fields(*, status: str, mode: str, reason: str, operation_risk: str) -> None:
    if status not in CAPABILITY_RESULT_STATUSES:
        raise ValueError(f"Invalid capability result status: {status}")
    if mode not in CAPABILITY_MODES:
        raise ValueError(f"Invalid capability mode: {mode}")
    if reason not in CAPABILITY_REASONS:
        raise ValueError(f"Invalid capability reason: {reason}")
    if operation_risk not in OPERATION_RISK_LEVELS:
        raise ValueError(f"Invalid operation risk: {operation_risk}")


def _capability_entry(
    capability_id: str,
    *,
    display_name: str,
    status: str,
    mode: str,
    reason: str,
    operation_risk: str,
    enabled_by_default: bool,
    enabled_in_current_run: bool,
    executed_in_current_run: bool,
    writes_runtime: bool,
    writes_processed_assets: bool = False,
    depends_on: list[str] | None = None,
    feeds_into: list[str] | None = None,
    integration_phase: str = "phase_1_capability_visibility",
    notes: list[str] | None = None,
) -> dict[str, Any]:
    validate_capability_fields(status=status, mode=mode, reason=reason, operation_risk=operation_risk)
    return {
        "capability_id": capability_id,
        "display_name": display_name,
        "status": status,
        "mode": mode,
        "reason": reason,
        "operation_risk": operation_risk,
        "enabled_by_default": enabled_by_default,
        "enabled_in_current_run": enabled_in_current_run,
        "executed_in_current_run": executed_in_current_run,
        "writes_runtime": writes_runtime,
        "writes_processed_assets": writes_processed_assets,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "depends_on": depends_on or [],
        "feeds_into": feeds_into or [],
        "integration_phase": integration_phase,
        "notes": notes or [],
    }


def build_capability_map() -> dict[str, Any]:
    capabilities = {
        "admin_control_plane": _capability_entry(
            "admin_control_plane",
            display_name="Prototype Admin Control Panel v2.0",
            status="connected",
            mode="run",
            reason="enabled_by_default",
            operation_risk="low",
            enabled_by_default=True,
            enabled_in_current_run=True,
            executed_in_current_run=True,
            writes_runtime=False,
            feeds_into=["online_incident_flow", "runtime_store_audit", "data_browser", "full_system_walkthrough"],
            notes=["Admin-facing facade for the research prototype lifecycle."],
        ),
        "online_incident_flow": _capability_entry(
            "online_incident_flow",
            display_name="Online Incident Flow",
            status="connected",
            mode="run",
            reason="enabled_by_default",
            operation_risk="medium",
            enabled_by_default=True,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=True,
            depends_on=["admin_control_plane", "safety_hitl_boundary"],
            feeds_into=["runtime_store_audit", "data_browser", "full_system_walkthrough"],
            notes=["Runs Integrated Prototype Walkthrough v1 through the admin facade when selected."],
        ),
        "runtime_store_audit": _capability_entry(
            "runtime_store_audit",
            display_name="Runtime Store and Audit JSONL",
            status="connected_cross_cutting",
            mode="run",
            reason="enabled_by_default",
            operation_risk="low",
            enabled_by_default=True,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=True,
            depends_on=["admin_control_plane"],
            feeds_into=["data_browser"],
            notes=["Writes only admin workflow records under data/runtime when runtime writes are enabled."],
        ),
        "data_browser": _capability_entry(
            "data_browser",
            display_name="Runtime Data Browser",
            status="connected",
            mode="read_only",
            reason="read_only",
            operation_risk="low",
            enabled_by_default=False,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=False,
            depends_on=["runtime_store_audit", "online_incident_flow", "offline_knowledge_flow"],
            integration_phase="phase_5_offline_data_browser_link",
            notes=[
                "Read-only asset summary adapter is available; it does not modify processed assets.",
                "Online incident flow link is available as a bounded read-only summary when session context exists.",
                "Offline knowledge dry-run link is available as a bounded read-only summary of source categories, asset readiness, pipeline stages, and review gates.",
            ],
        ),
        "offline_knowledge_flow": _capability_entry(
            "offline_knowledge_flow",
            display_name="Offline Knowledge Flow",
            status="preview_only",
            mode="dry_run",
            reason="dry_run_only",
            operation_risk="medium",
            enabled_by_default=False,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=False,
            integration_phase="phase_4_offline_knowledge_dryrun_adapter",
            notes=[
                "Offline knowledge dry-run adapter is available; it does not start crawlers, perform ingestion, or write processed assets."
            ],
        ),
        "evaluation_ablation": _capability_entry(
            "evaluation_ablation",
            display_name="Evaluation and Ablation Preview",
            status="preview_only",
            mode="preview",
            reason="preview_only",
            operation_risk="low",
            enabled_by_default=False,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=False,
            depends_on=["online_incident_flow", "offline_knowledge_flow"],
            integration_phase="phase_5_versioned_evaluation_summary",
            notes=[
                "Evaluation preview adapter is available; it does not execute full benchmark or write experiment databases.",
                "Online incident flow link is available for bounded preview metric binding when latest_context exists.",
                "Offline knowledge dry-run link is available for bounded preview metrics about source categories, asset readiness, pipeline stages, and review gates.",
                "Versioned evaluation summary v1 is available for preview-only reporting across online and offline metric links.",
            ],
        ),
        "full_system_walkthrough": _capability_entry(
            "full_system_walkthrough",
            display_name="Admin Full System Walkthrough",
            status="connected",
            mode="run",
            reason="selected_by_user",
            operation_risk="medium",
            enabled_by_default=False,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=False,
            depends_on=[
                "online_incident_flow",
                "data_browser",
                "offline_knowledge_flow",
                "evaluation_ablation",
                "runtime_store_audit",
                "safety_hitl_boundary",
            ],
            integration_phase="phase_6_full_system_walkthrough",
            notes=[
                "Admin full-system walkthrough is available as a demo orchestration across online flow, data browser, offline dry-run, and evaluation preview.",
                "It does not enable real-world execution, LLM decision authority, offline ingestion, benchmark execution, or processed asset writes.",
            ],
        ),
        "deterministic_composer": _capability_entry(
            "deterministic_composer",
            display_name="Deterministic Briefing Composer",
            status="connected",
            mode="deterministic",
            reason="canonical_pipeline_stage",
            operation_risk="low",
            enabled_by_default=True,
            enabled_in_current_run=True,
            executed_in_current_run=True,
            writes_runtime=False,
            notes=["Bilingual output uses fixed templates and cannot alter safety gates."],
        ),
        "safety_hitl_boundary": _capability_entry(
            "safety_hitl_boundary",
            display_name="Safety and HITL Boundary",
            status="connected_cross_cutting",
            mode="run",
            reason="safety_boundary",
            operation_risk="high",
            enabled_by_default=True,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=False,
            depends_on=["online_incident_flow"],
            feeds_into=["runtime_store_audit"],
            notes=[
                "Admin approval is demo workflow state only and does not confirm real-world field facts.",
                "No final response authorizes real-world emergency execution.",
            ],
        ),
        "real_world_execution": _capability_entry(
            "real_world_execution",
            display_name="Real-world Emergency Execution",
            status="disabled_by_design",
            mode="forbidden",
            reason="disabled_by_design",
            operation_risk="forbidden",
            enabled_by_default=False,
            enabled_in_current_run=False,
            executed_in_current_run=False,
            writes_runtime=False,
            notes=["Forbidden by design in this research prototype."],
        ),
    }
    return {
        "stage": "admin_capability_map_v1",
        "map_type": "static_integration_map",
        "dynamic_execution_map": False,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "capability_order": list(capabilities.keys()),
        "capabilities": capabilities,
    }


def build_capability_map_summary(capability_map: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = capability_map or build_capability_map()
    capabilities = payload.get("capabilities") or {}
    entries = [entry for entry in capabilities.values() if isinstance(entry, dict)]
    connected_count = sum(1 for entry in entries if "connected" in str(entry.get("status") or ""))
    partial_connected_count = sum(1 for entry in entries if entry.get("status") == "partial_connected")
    connected_cross_cutting_count = sum(1 for entry in entries if entry.get("status") == "connected_cross_cutting")
    preview_only_count = sum(1 for entry in entries if entry.get("status") == "preview_only")
    optional_disabled_count = sum(1 for entry in entries if entry.get("status") == "optional_disabled_by_default")
    disabled_by_design_count = sum(1 for entry in entries if entry.get("status") == "disabled_by_design")
    not_yet_integrated_count = sum(1 for entry in entries if entry.get("status") == "not_yet_integrated")
    disabled_or_forbidden_count = sum(
        1
        for entry in entries
        if entry.get("status") in {"optional_disabled_by_default", "disabled_by_design", "not_yet_integrated"}
        or entry.get("mode") == "forbidden"
    )
    read_only_count = sum(1 for entry in entries if entry.get("mode") == "read_only")
    run_mode_count = sum(1 for entry in entries if entry.get("mode") == "run")
    preview_mode_count = sum(1 for entry in entries if entry.get("mode") == "preview")
    dry_run_count = sum(1 for entry in entries if entry.get("mode") == "dry_run")
    off_mode_count = sum(1 for entry in entries if entry.get("mode") == "off")
    forbidden_count = sum(1 for entry in entries if entry.get("mode") == "forbidden")
    writes_runtime_count = sum(1 for entry in entries if entry.get("writes_runtime") is True)
    writes_processed_assets_count = sum(1 for entry in entries if entry.get("writes_processed_assets") is True)
    return {
        "total_capabilities": len(entries),
        "connected_count": connected_count,
        "partial_connected_count": partial_connected_count,
        "connected_cross_cutting_count": connected_cross_cutting_count,
        "preview_only_count": preview_only_count,
        "optional_disabled_count": optional_disabled_count,
        "disabled_by_design_count": disabled_by_design_count,
        "not_yet_integrated_count": not_yet_integrated_count,
        "disabled_or_forbidden_count": disabled_or_forbidden_count,
        "read_only_count": read_only_count,
        "run_mode_count": run_mode_count,
        "preview_mode_count": preview_mode_count,
        "dry_run_count": dry_run_count,
        "off_mode_count": off_mode_count,
        "forbidden_count": forbidden_count,
        "writes_runtime_count": writes_runtime_count,
        "writes_processed_assets_count": writes_processed_assets_count,
        "llm_enabled_by_default": False,
        "real_world_execution_allowed": False,
        "processed_assets_modified": False,
    }


def build_capability_result(
    *,
    capability_id: str,
    stage: str,
    status: str,
    mode: str,
    reason: str,
    operation_risk: str,
    enabled_in_current_run: bool = False,
    executed_in_current_run: bool = False,
    writes_runtime: bool = False,
    writes_processed_assets: bool = False,
    runtime_records_written: bool = False,
    summary: dict[str, Any] | None = None,
    warnings: list[str] | None = None,
    research_demo_only: bool = True,
    real_world_execution_allowed: bool = False,
    allow_llm: bool = False,
    allow_persist: bool = False,
    automatic_ingestion_performed: bool = False,
    processed_assets_modified: bool = False,
) -> dict[str, Any]:
    validate_capability_result_fields(status=status, mode=mode, reason=reason, operation_risk=operation_risk)
    return {
        "capability_id": capability_id,
        "stage": stage,
        "status": status,
        "mode": mode,
        "reason": reason,
        "operation_risk": operation_risk,
        "enabled_in_current_run": enabled_in_current_run,
        "executed_in_current_run": executed_in_current_run,
        "research_demo_only": research_demo_only,
        "real_world_execution_allowed": real_world_execution_allowed,
        "allow_llm": allow_llm,
        "allow_persist": allow_persist,
        "automatic_ingestion_performed": automatic_ingestion_performed,
        "processed_assets_modified": processed_assets_modified,
        "writes_runtime": writes_runtime,
        "writes_processed_assets": writes_processed_assets,
        "runtime_records_written": runtime_records_written,
        "summary": summary or {},
        "warnings": warnings or [],
    }


def status_from_review_choice(review_choice: str) -> str:
    choice = review_choice.strip().lower().replace(" ", "_")
    mapping = {
        "approve": "approved",
        "approved": "approved",
        "reject": "rejected",
        "rejected": "rejected",
        "pending": "pending_approval",
        "save_pending": "pending_approval",
        "pending_approval": "pending_approval",
    }
    if choice not in mapping:
        raise ValueError("review_choice must be approved, rejected, or pending.")
    return mapping[choice]


def build_admin_workflow_state_note(incident_record: AdminIncidentRecord) -> str | None:
    if incident_record.status != "approved":
        return None
    if (
        incident_record.hitl_status in CONFIRMED_HITL_STATUSES
        and incident_record.final_response_allowed is True
    ):
        return None

    hitl_status = incident_record.hitl_status or "unknown"
    return (
        "Note: this approval updates the admin workflow state only. "
        f"The underlying integrated HITL result remains {hitl_status} in this v2.0 admin workflow. / "
        "注意：该 approval 只更新 admin workflow 状态；"
        f"在 v2.0 admin workflow 中，底层 integrated HITL 结果仍保持 {hitl_status}。"
    )


def print_review_result(incident_record: AdminIncidentRecord) -> None:
    print(DEMO_APPROVAL_BOUNDARY)
    print(f"Demo workflow state: {incident_record.status}")
    workflow_note = build_admin_workflow_state_note(incident_record)
    if workflow_note:
        print(workflow_note)


def build_incident_record(
    *,
    session: AdminSession,
    scenario_text: str,
    context: dict[str, Any],
    review_choice: str,
) -> AdminIncidentRecord:
    run_summary = context.get("run_summary") or {}
    hitl_result = context.get("hitl_result") or {}
    final_response = context.get("deterministic_final_response") or {}
    status = status_from_review_choice(review_choice)

    return AdminIncidentRecord(
        incident_id=f"admin-incident-{uuid.uuid4().hex[:12]}",
        operator_name=session.operator_name,
        created_at=utc_now(),
        scenario_text=scenario_text,
        status=status,
        risk_level=extract_risk_level(context),
        hitl_status=hitl_result.get("status") or run_summary.get("hitl_status"),
        final_status=final_response.get("final_status") or run_summary.get("final_status"),
        final_response_allowed=final_response.get("final_response_allowed")
        if "final_response_allowed" in final_response
        else run_summary.get("final_response_allowed"),
        evidence_bundle_count=len(context.get("evidence_bundles") or []),
        real_world_execution_allowed=False,
        research_demo_only=True,
        demo_mode=True,
        allow_llm=False,
        allow_persist=False,
        automatic_ingestion_performed=False,
        processed_assets_modified=False,
        approval_boundary=DEMO_APPROVAL_BOUNDARY,
        run_summary=run_summary,
        context_snapshot=build_context_snapshot(context),
    )


def save_incident_record(
    incident_record: AdminIncidentRecord,
    *,
    runtime_dir: Path = RUNTIME_DIR,
    write_runtime_records: bool = True,
) -> None:
    if write_runtime_records:
        append_jsonl(runtime_dir / ADMIN_INCIDENTS_PATH.name, asdict(incident_record))


def run_integrated_for_admin(
    scenario_text: str,
    *,
    image: str | None = None,
    vision_config: str | None = None,
) -> dict[str, Any]:
    if image or not INTEGRATED_WALKTHROUGH_PATH.exists():
        return build_admin_context_from_run_scenario_pipeline(
            scenario_text,
            image=image,
            vision_config=vision_config,
        )
    module = load_integrated_walkthrough_module()
    return module.run_integrated_walkthrough(
        scenario=scenario_text,
        allow_llm=False,
        simulate_human_approval=False,
        full_json=True,
    )


@dataclass
class PrototypeAdminApp:
    session: AdminSession
    runtime_dir: Path = RUNTIME_DIR
    write_runtime_records: bool = True
    latest_scenario: str | None = None
    latest_image: str | None = None
    latest_vision_config: str | None = None
    latest_context: dict[str, Any] | None = None
    latest_record: AdminIncidentRecord | None = None
    audit_records: list[AdminAuditRecord] = field(default_factory=list)

    def require_auth(self) -> None:
        if not self.session.authenticated:
            raise PermissionError("Demo operator authentication failed.")

    def audit(
        self,
        *,
        action: str,
        target_type: str,
        target_id: str | None = None,
        result: str = "completed",
        details: dict[str, Any] | None = None,
    ) -> AdminAuditRecord:
        audit_record = build_audit_record(
            self.session,
            action=action,
            target_type=target_type,
            target_id=target_id,
            result=result,
            details=details,
        )
        self.audit_records.append(audit_record)
        maybe_write_audit(
            audit_record,
            runtime_dir=self.runtime_dir,
            write_runtime_records=self.write_runtime_records,
        )
        return audit_record

    def new_incident(
        self,
        scenario_text: str,
        *,
        image: str | None = None,
        vision_config: str | None = None,
    ) -> dict[str, Any]:
        self.require_auth()
        scenario_text = scenario_text.strip()
        if not scenario_text:
            raise ValueError("Scenario text cannot be empty.")

        self.latest_scenario = scenario_text
        self.latest_image = image
        self.latest_vision_config = vision_config
        self.latest_context = None
        self.latest_record = None
        self.audit(
            action="new_incident_input",
            target_type="scenario_text",
            result="accepted",
            details={
                "scenario_length": len(scenario_text),
                "image_media_present": bool(image),
                "real_world_execution_allowed": False,
            },
        )
        return {
            "stage": "admin_new_incident_input",
            "status": "accepted",
            "scenario_text": scenario_text,
            "research_demo_only": True,
            "demo_mode": True,
            "image_observation": "research-only" if image else "not_selected",
            "no_real_world_alerting": True,
            "real_world_execution_allowed": False,
        }

    def run_integrated(self) -> dict[str, Any]:
        self.require_auth()
        if not self.latest_scenario:
            raise ValueError("Scenario text is required before running the integrated walkthrough.")

        context = run_integrated_for_admin(
            self.latest_scenario,
            image=self.latest_image,
            vision_config=self.latest_vision_config,
        )
        self.latest_context = context
        self.latest_record = None
        self.audit(
            action="run_integrated_incident_walkthrough",
            target_type="prototype_run_context",
            result=str((context.get("run_summary") or {}).get("status") or "completed"),
            details={
                "hitl_status": (context.get("hitl_result") or {}).get("status"),
                "final_status": (context.get("deterministic_final_response") or {}).get("final_status"),
                "llm_used": False,
                "image_observation_selected": bool(self.latest_image),
                "no_real_world_alerting": True,
            },
        )
        return context

    def review_hitl(self, review_choice: str) -> AdminIncidentRecord:
        self.require_auth()
        if self.latest_context is None:
            raise ValueError("Run integrated walkthrough before reviewing HITL gate.")

        incident_record = build_incident_record(
            session=self.session,
            scenario_text=self.latest_scenario or "",
            context=self.latest_context,
            review_choice=review_choice,
        )
        self.latest_record = incident_record
        self.audit(
            action="review_hitl_gate",
            target_type="incident_record",
            target_id=incident_record.incident_id,
            result=incident_record.status,
            details={
                "approval_boundary": DEMO_APPROVAL_BOUNDARY,
                "hitl_status": incident_record.hitl_status,
                "demo_workflow_state_only": True,
            },
        )
        return incident_record

    def save_incident(self) -> dict[str, Any]:
        self.require_auth()
        if self.latest_record is None:
            raise ValueError("Review HITL gate before saving an incident record.")

        save_incident_record(
            self.latest_record,
            runtime_dir=self.runtime_dir,
            write_runtime_records=self.write_runtime_records,
        )
        result = "written_to_runtime_jsonl" if self.write_runtime_records else "preview_only"
        self.audit(
            action="save_incident_record",
            target_type="incident_record",
            target_id=self.latest_record.incident_id,
            result=result,
            details={
                "runtime_path": str(self.runtime_dir / ADMIN_INCIDENTS_PATH.name),
                "processed_assets_modified": False,
            },
        )
        return {
            "stage": "admin_save_incident_record",
            "status": result,
            "incident_id": self.latest_record.incident_id,
            "runtime_path": str(self.runtime_dir / ADMIN_INCIDENTS_PATH.name),
            "runtime_records_written": self.write_runtime_records,
            "processed_assets_modified": False,
        }

    def show_context(self) -> dict[str, Any]:
        self.require_auth()
        if self.latest_record is not None:
            snapshot = dict(self.latest_record.context_snapshot)
            target_type = "incident_record"
            target_id = self.latest_record.incident_id
            evidence_bundle_count = self.latest_record.evidence_bundle_count
        elif self.latest_context is not None:
            snapshot = build_context_snapshot(self.latest_context)
            target_type = "prototype_run_context"
            target_id = None
            evidence_bundle_count = len(self.latest_context.get("evidence_bundles") or [])
        else:
            raise ValueError("No incident context available yet.")

        self.audit(
            action="incident_context_browser",
            target_type=target_type,
            target_id=target_id,
            result="context_snapshot_available",
            details={
                "context_sections": sorted(snapshot.keys()),
                "evidence_bundle_count": evidence_bundle_count,
            },
        )
        return snapshot

    def data_browser_summary(self, *, offline_dry_run_summary: dict[str, Any] | None = None) -> dict[str, Any]:
        self.require_auth()
        summary = build_data_asset_summary(REPO_ROOT)
        online_link = build_online_data_browser_link(
            repo_root=REPO_ROOT,
            runtime_dir=self.runtime_dir,
            session=asdict(self.session),
            latest_scenario=self.latest_scenario,
            latest_context=self.latest_context,
            latest_record=asdict(self.latest_record) if self.latest_record else None,
        )
        if offline_dry_run_summary is None:
            offline_dry_run_summary = build_offline_knowledge_dry_run(REPO_ROOT)
        offline_link = build_offline_data_browser_link(
            offline_dry_run_summary=offline_dry_run_summary,
        )
        summary["cross_module_links"] = {
            "online_incident_flow": online_link,
            "offline_knowledge_flow": offline_link,
        }
        warnings = (
            list(summary.get("warnings") or [])
            + list(online_link.get("warnings") or [])
            + list(offline_link.get("warnings") or [])
        )
        result = build_capability_result(
            capability_id="data_browser",
            stage="admin_data_browser_readonly_v1",
            status="completed",
            mode="read_only",
            reason="read_only",
            operation_risk="low",
            enabled_in_current_run=True,
            executed_in_current_run=True,
            writes_runtime=False,
            writes_processed_assets=False,
            runtime_records_written=False,
            summary=summary,
            warnings=warnings,
            research_demo_only=True,
            real_world_execution_allowed=False,
            allow_llm=False,
            allow_persist=False,
            automatic_ingestion_performed=False,
            processed_assets_modified=False,
        )
        self.audit(
            action="view_data_asset_summary",
            target_type="admin_data_browser",
            result="completed",
            details={
                "asset_group_count": len((summary.get("asset_groups") or {})),
                "processed_assets_modified": False,
            },
        )
        return result

    def offline_knowledge_dry_run(self, *, offline_dry_run_summary: dict[str, Any] | None = None) -> dict[str, Any]:
        self.require_auth()
        summary = (
            build_offline_knowledge_dry_run(REPO_ROOT)
            if offline_dry_run_summary is None
            else offline_dry_run_summary
        )
        result = build_capability_result(
            capability_id="offline_knowledge_flow",
            stage="admin_offline_knowledge_dryrun_v1",
            status="preview_only",
            mode="dry_run",
            reason="dry_run_only",
            operation_risk="medium",
            enabled_in_current_run=True,
            executed_in_current_run=True,
            writes_runtime=False,
            writes_processed_assets=False,
            runtime_records_written=False,
            summary=summary,
            warnings=list(summary.get("warnings") or []),
            research_demo_only=True,
            real_world_execution_allowed=False,
            allow_llm=False,
            # allow_persist=False means no processed knowledge asset write and no automatic ingestion.
            # Runtime JSONL under data/runtime/ is still allowed as admin workflow records.
            allow_persist=False,
            automatic_ingestion_performed=False,
            processed_assets_modified=False,
        )
        self.audit(
            action="offline_knowledge_dry_run",
            target_type="admin_preview",
            result="preview_only",
            details={
                "dry_run_only": True,
                "crawler_started": False,
                "scheduler_started": False,
                "automatic_ingestion_performed": False,
                "raw_assets_modified": False,
                "interim_assets_modified": False,
                "processed_assets_modified": False,
            },
        )
        return result

    def preview_offline(self) -> dict[str, Any]:
        return self.offline_knowledge_dry_run()

    def evaluation_preview(self, *, offline_dry_run_summary: dict[str, Any] | None = None) -> dict[str, Any]:
        self.require_auth()
        summary = build_evaluation_preview(REPO_ROOT)
        online_link = build_online_evaluation_link(
            latest_scenario=self.latest_scenario,
            latest_context=self.latest_context,
            latest_record=asdict(self.latest_record) if self.latest_record else None,
        )
        if offline_dry_run_summary is None:
            offline_dry_run_summary = build_offline_knowledge_dry_run(REPO_ROOT)
        offline_link = build_offline_evaluation_link(
            offline_dry_run_summary=offline_dry_run_summary,
        )
        summary["cross_module_links"] = {
            "online_incident_flow": online_link,
            "offline_knowledge_flow": offline_link,
        }
        versioned_summary = build_versioned_evaluation_summary(
            evaluation_preview=summary,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )
        summary["versioned_evaluation_summary"] = versioned_summary
        warnings = (
            list(summary.get("warnings") or [])
            + list(online_link.get("warnings") or [])
            + list(offline_link.get("warnings") or [])
            + list(versioned_summary.get("warnings") or [])
        )
        result = build_capability_result(
            capability_id="evaluation_ablation",
            stage="admin_evaluation_preview_v1",
            status="preview_only",
            mode="preview",
            reason="preview_only",
            operation_risk="low",
            enabled_in_current_run=True,
            executed_in_current_run=True,
            writes_runtime=False,
            writes_processed_assets=False,
            runtime_records_written=False,
            summary=summary,
            warnings=warnings,
            research_demo_only=True,
            real_world_execution_allowed=False,
            allow_llm=False,
            allow_persist=False,
            automatic_ingestion_performed=False,
            processed_assets_modified=False,
        )
        self.audit(
            action="preview_evaluation_flow",
            target_type="admin_preview",
            result="preview_only",
            details={
                "preview_only": True,
                "evaluation_executed": False,
                "experiment_database_written": False,
                "report_directory_database_created": False,
                "processed_assets_modified": False,
            },
        )
        return result

    def preview_evaluation(self) -> dict[str, Any]:
        return self.evaluation_preview()

    def full_system_walkthrough(
        self,
        *,
        scenario_text: str,
        review_choice: str = "pending",
        save_incident_record: bool = False,
        image: str | None = None,
        vision_config: str | None = None,
    ) -> dict[str, Any]:
        self.require_auth()

        self.new_incident(
            scenario_text,
            image=image,
            vision_config=vision_config,
        )
        online_result = self.run_integrated()
        hitl_record = self.review_hitl(review_choice)
        save_result: dict[str, Any] | None = None
        if save_incident_record:
            save_result = self.save_incident()

        offline_dry_run_summary = build_offline_knowledge_dry_run(REPO_ROOT)
        data_browser_result = self.data_browser_summary(offline_dry_run_summary=offline_dry_run_summary)
        offline_knowledge_result = self.offline_knowledge_dry_run(offline_dry_run_summary=offline_dry_run_summary)
        evaluation_result = self.evaluation_preview(offline_dry_run_summary=offline_dry_run_summary)
        summary = build_full_system_walkthrough_summary(
            scenario_text=scenario_text,
            online_result=online_result,
            hitl_record=asdict(hitl_record),
            data_browser_result=data_browser_result,
            offline_knowledge_result=offline_knowledge_result,
            evaluation_result=evaluation_result,
        )
        incident_record_runtime_written = bool((save_result or {}).get("runtime_records_written"))
        result = build_capability_result(
            capability_id="full_system_walkthrough",
            stage="admin_full_system_walkthrough_v1",
            status="completed",
            mode="run",
            reason="selected_by_user",
            operation_risk="medium",
            enabled_in_current_run=True,
            executed_in_current_run=True,
            writes_runtime=incident_record_runtime_written,
            writes_processed_assets=False,
            runtime_records_written=incident_record_runtime_written,
            summary=summary,
            warnings=list(summary.get("warnings") or []),
            research_demo_only=True,
            real_world_execution_allowed=False,
            allow_llm=False,
            allow_persist=False,
            automatic_ingestion_performed=False,
            processed_assets_modified=False,
        )
        result["incident_record_saved"] = save_incident_record
        result["incident_record_runtime_records_written"] = incident_record_runtime_written
        result["incident_record_save_status"] = (save_result or {}).get("status")
        self.audit(
            action="full_system_walkthrough",
            target_type="admin_full_system_walkthrough",
            result="completed",
            details={
                "save_incident_record": save_incident_record,
                "incident_record_runtime_records_written": incident_record_runtime_written,
                "ready_for_demo_presentation": (summary.get("readiness_summary") or {}).get(
                    "ready_for_demo_presentation"
                ),
                "real_world_execution_allowed": False,
                "processed_assets_modified": False,
            },
        )
        return result

    def capability_map(self) -> dict[str, Any]:
        self.require_auth()
        payload = build_capability_map()
        self.audit(
            action="view_capability_map",
            target_type="admin_capability_map",
            result="completed",
            details={
                "total_capabilities": len(payload.get("capabilities") or {}),
                "processed_assets_modified": False,
            },
        )
        return payload

    def read_audit_log(self, limit: int = 20) -> list[dict[str, Any]]:
        self.require_auth()
        return read_jsonl(self.runtime_dir / ADMIN_AUDIT_LOG_PATH.name, limit=limit)

    def read_incident_log(self, limit: int = 20) -> list[dict[str, Any]]:
        self.require_auth()
        return read_jsonl(self.runtime_dir / ADMIN_INCIDENTS_PATH.name, limit=limit)

    def version_details(self) -> dict[str, Any]:
        self.require_auth()
        return build_version_details()


def create_app(
    operator_name: str,
    admin_password: str,
    runtime_dir: Path = RUNTIME_DIR,
    write_runtime_records: bool = True,
) -> PrototypeAdminApp:
    session = create_demo_session(operator_name, admin_password)
    app = PrototypeAdminApp(
        session=session,
        runtime_dir=runtime_dir,
        write_runtime_records=write_runtime_records,
    )
    app.audit(
        action="demo_operator_login",
        target_type="admin_session",
        target_id=session.session_id,
        result="authenticated" if session.authenticated else "rejected",
        details={"operator_name": session.operator_name},
    )
    app.require_auth()
    return app


def run_online_lifecycle(
    *,
    operator_name: str,
    admin_password: str,
    scenario_text: str,
    review_choice: str = "pending",
    runtime_dir: Path = RUNTIME_DIR,
    write_runtime_records: bool = True,
    image: str | None = None,
    vision_config: str | None = None,
) -> AdminLifecycleResult:
    app = create_app(
        operator_name,
        admin_password,
        runtime_dir=runtime_dir,
        write_runtime_records=write_runtime_records,
    )
    app.new_incident(
        scenario_text,
        image=image,
        vision_config=vision_config,
    )
    app.run_integrated()
    incident_record = app.review_hitl(review_choice)
    app.save_incident()
    app.show_context()

    return AdminLifecycleResult(
        stage="prototype_admin_control_panel_v2_online_lifecycle",
        research_demo_only=True,
        demo_mode=True,
        real_world_execution_allowed=False,
        allow_llm=False,
        allow_persist=False,
        automatic_ingestion_performed=False,
        processed_assets_modified=False,
        session=asdict(app.session),
        incident_record=asdict(incident_record),
        audit_records=[asdict(item) for item in app.audit_records],
        runtime_records_written=write_runtime_records,
        runtime_dir=str(runtime_dir),
    )


def print_session_header(session: AdminSession) -> None:
    print("\nPrototype Admin Control Panel v2.0")
    print(f"Current operator: {session.operator_name}")
    print(f"Session: {'authenticated' if session.authenticated else 'unauthenticated'}")
    print("Demo mode: true")
    print("Real-world execution: false")
    print("Agent Brain mode: deterministic")
    print("Allow persist: false")
    print("Processed assets modified: false")
    print("Image observation: research-only")
    print("Real-world alerting: false")


def print_menu(session: AdminSession) -> None:
    print_session_header(session)
    print("""
0. Full System Walkthrough / Full demo overview

1. Online Incident Flow / 在线事件流程
   1.1 New incident input / 新事件输入
   1.2 Run integrated incident walkthrough / 运行集成事件流程
   1.3 Review HITL gate / 人工审核门控
   1.4 Save incident record / 保存事件记录
   1.5 Incident context browser / 事件上下文读取

2. Offline Knowledge Flow / 离线知识流程
   2.1 Static knowledge refresh dry-run / 静态知识刷新 dry-run
   2.2 Data asset summary / 数据资产只读摘要

3. Version + Evaluation / 版本控制与评估
   3.1 View version details / 查看版本详情
   3.2 Scenario matrix preview / 场景矩阵预览
   3.3 Ablation experiment preview / 消融实验预览
   3.4 View capability map / 查看能力地图

4. Audit Log / 审计日志
   4.1 View current session audit log / 查看当前 session 审计日志
   4.2 View incident operation logs / 查看事件操作日志

5. Exit
""")


def run_interactive(
    *,
    image: str | None = None,
    vision_config: str | None = None,
) -> None:
    print("Prototype Admin Control Panel v2.0 - Demo Login")
    operator_name = input("Operator name: ").strip()
    admin_password = getpass.getpass("Demo admin password: ")
    try:
        app = create_app(operator_name, admin_password)
    except PermissionError:
        print("Authentication failed. Demo password is required for this research prototype.")
        raise SystemExit(2)
    print_session_header(app.session)

    while True:
        print_menu(app.session)
        choice = input("Select an option: ").strip().lower()

        if choice in {"5", "exit", "q", "quit"}:
            print("Exiting Prototype Admin Control Panel v2.0.")
            return

        if choice in {"0", "full", "full system", "walkthrough"}:
            scenario_text = app.latest_scenario or DEFAULT_FULL_SYSTEM_SCENARIO
            try:
                result = app.full_system_walkthrough(
                    scenario_text=scenario_text,
                    review_choice="pending",
                    save_incident_record=False,
                    image=image,
                    vision_config=vision_config,
                )
            except ValueError as exc:
                print(str(exc))
                continue
            print(json.dumps(result, ensure_ascii=False, indent=2, default=json_default))
            continue

        if choice in {"1.1", "new", "new incident"}:
            try:
                app.new_incident(
                    input("Scenario text: "),
                    image=image,
                    vision_config=vision_config,
                )
            except ValueError as exc:
                print(str(exc))
                continue
            print("New incident input accepted in demo mode.")
            continue

        if choice in {"1.2", "run", "integrated"}:
            if not app.latest_scenario:
                try:
                    app.new_incident(
                        input("Scenario text: "),
                        image=image,
                        vision_config=vision_config,
                    )
                except ValueError as exc:
                    print(str(exc))
                    continue
            latest_context = app.run_integrated()
            print(json.dumps(latest_context.get("run_summary") or {}, ensure_ascii=False, indent=2))
            continue

        if choice in {"1.3", "review", "hitl"}:
            if app.latest_context is None:
                print("Run integrated walkthrough first.")
                continue
            review_choice = input("Review result [approved/rejected/pending]: ").strip() or "pending"
            try:
                latest_record = app.review_hitl(review_choice)
            except ValueError as exc:
                print(str(exc))
                continue
            print_review_result(latest_record)
            continue

        if choice in {"1.4", "save"}:
            if app.latest_record is None:
                print("Review HITL gate first.")
                continue
            save_result = app.save_incident()
            print(f"Saved runtime incident record: {save_result['incident_id']}")
            print("Processed assets modified: false")
            continue

        if choice in {"1.5", "context"}:
            if app.latest_record is None and app.latest_context is None:
                print("No incident context available yet.")
                continue
            print(json.dumps(app.show_context(), ensure_ascii=False, indent=2, default=json_default))
            continue

        if choice == "2.1":
            print(json.dumps(app.offline_knowledge_dry_run(), ensure_ascii=False, indent=2))
            continue

        if choice == "2.2":
            print(json.dumps(app.data_browser_summary(), ensure_ascii=False, indent=2))
            continue

        if choice in {"3.2", "3.3"}:
            print(json.dumps(app.evaluation_preview(), ensure_ascii=False, indent=2))
            continue

        if choice == "3.4":
            print(json.dumps(app.capability_map(), ensure_ascii=False, indent=2))
            continue

        if choice == "3.1":
            print(json.dumps(app.version_details(), ensure_ascii=False, indent=2))
            continue

        if choice in {"4.1", "audit"}:
            rows = app.read_audit_log()
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            continue

        if choice == "4.2":
            rows = app.read_incident_log()
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            continue

        print("Unknown option. Please select a valid admin demo option.")


def build_version_details() -> dict[str, Any]:
    return {
        "stage": "admin_control_panel_v2_version_details",
        "research_demo_only": True,
        "demo_mode": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "admin_panel_version": "v2.0-online-lifecycle",
        "integrated_walkthrough": "v1",
        "implemented_scope": [
            "login/session",
            "new incident input",
            "integrated walkthrough wrapper",
            "HITL workflow review state",
            "minimal runtime incident JSONL record",
            "incident context snapshot",
            "runtime audit JSONL log",
            "evaluation preview adapter",
            "offline knowledge dry-run adapter",
            "online incident to data browser link",
            "online incident to evaluation preview link",
            "offline knowledge to data browser link",
            "offline knowledge to evaluation preview link",
            "versioned evaluation summary",
            "admin full-system walkthrough",
        ],
        "deferred_scope": [
            "source registry",
            "real scheduler",
            "offline ingestion database",
            "experiment report database",
            "JWT/OAuth/RBAC",
            "UI server",
        ],
        "processed_assets_modified": False,
        "automatic_ingestion_performed": False,
        "capability_map_summary": build_capability_map_summary(),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Prototype Admin Control Panel v2.0 safe admin demo facade.")
    parser.add_argument("--operator", default=None, help="Demo operator name for non-interactive runs.")
    parser.add_argument("--admin-password", default=None, help="Demo password for non-interactive runs.")
    parser.add_argument("--scenario", default=None, help="Incident scenario text for non-interactive runs.")
    parser.add_argument(
        "--image",
        default=None,
        help="Research-only local image observation; no real-world alerting.",
    )
    parser.add_argument(
        "--vision-config",
        default="configs/runtime/stages/vision_provider_v1.yaml",
        help="Versioned visual provider config used only when --image is present.",
    )
    parser.add_argument(
        "--review",
        default="pending",
        choices=["approved", "rejected", "pending", "approve", "reject", "save_pending"],
        help="Demo HITL workflow state to save for non-interactive runs.",
    )
    parser.add_argument(
        "--runtime-dir",
        default=str(RUNTIME_DIR),
        help="Directory for runtime JSONL records. Defaults to data/runtime.",
    )
    parser.add_argument(
        "--no-runtime-write",
        action="store_true",
        help="Preview the lifecycle without writing data/runtime JSONL records.",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Run the full v2.0 online lifecycle once and print JSON.",
    )
    parser.add_argument(
        "--full-system-walkthrough",
        action="store_true",
        help="Run the safe admin full-system walkthrough in non-interactive mode.",
    )
    parser.add_argument(
        "--version-details",
        action="store_true",
        help="Print implemented/deferred v2.0 scope and exit.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.version_details:
        print(json.dumps(build_version_details(), ensure_ascii=False, indent=2))
        return

    if not args.non_interactive:
        run_interactive(image=args.image, vision_config=args.vision_config)
        return

    missing = [
        name
        for name, value in {
            "--operator": args.operator,
            "--admin-password": args.admin_password,
            "--scenario": args.scenario,
        }.items()
        if not value
    ]
    if missing:
        raise SystemExit(f"Missing required non-interactive argument(s): {', '.join(missing)}")

    if args.full_system_walkthrough:
        app = create_app(
            args.operator,
            args.admin_password,
            runtime_dir=Path(args.runtime_dir),
            write_runtime_records=not args.no_runtime_write,
        )
        result = app.full_system_walkthrough(
            scenario_text=args.scenario,
            review_choice=args.review,
            save_incident_record=False,
            image=args.image,
            vision_config=args.vision_config,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2, default=json_default))
        return

    result = run_online_lifecycle(
        operator_name=args.operator,
        admin_password=args.admin_password,
        scenario_text=args.scenario,
        review_choice=args.review,
        runtime_dir=Path(args.runtime_dir),
        write_runtime_records=not args.no_runtime_write,
        image=args.image,
        vision_config=args.vision_config,
    )
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2, default=json_default))


if __name__ == "__main__":
    main()
