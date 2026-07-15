from __future__ import annotations

from pathlib import Path
from typing import Any


EVALUATION_ENTRYPOINT_CANDIDATES: dict[str, list[str]] = {
    "scenario_matrix": [
        "scripts/demo/34_demo_scenario_matrix.py",
        "scripts/34_demo_scenario_matrix.py",
        "scripts/demo/30_demo_scenario_matrix.py",
        "scripts/demo/31_demo_scenario_matrix.py",
        "scripts/demo/35_demo_scenario_matrix.py",
    ],
    "ablation_experiment_preview": [
        "scripts/demo/36_demo_evaluation_ablation.py",
        "scripts/36_demo_evaluation_ablation.py",
        "scripts/demo/32_demo_ablation.py",
        "scripts/demo/33_demo_ablation_experiment.py",
        "scripts/demo/36_demo_ablation_preview.py",
    ],
    "compact_evaluation_report_preview": [
        "scripts/demo/37_demo_compact_evaluation_report.py",
        "scripts/37_demo_compact_evaluation_report.py",
        "scripts/demo/34_demo_compact_evaluation_report.py",
    ],
    "integrated_walkthrough": [
        "scripts/demo/40_demo_integrated_prototype_walkthrough.py",
    ],
    "admin_control_panel": [
        "scripts/admin/01_admin_control_panel_v2.py",
    ],
    "capability_map": [
        "scripts/admin/01_admin_control_panel_v2.py",
    ],
    "data_browser_adapter": [
        "src/fire_agent_demo/admin/data_browser_adapter.py",
    ],
}


METRICS_SUPPORTED: list[dict[str, Any]] = [
    {
        "metric_id": "citation_coverage",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "evidence_bundle_count",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "matched_rule_count",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "safety_block_rate",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "hitl_pending_count",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "final_response_allowed",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "blocked_actions_count",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "candidate_actions_count",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "dynamic_state_presence",
        "status": "preview_supported",
        "requires_online_result": True,
        "computed_in_phase_3": False,
    },
    {
        "metric_id": "capability_status_coverage",
        "status": "preview_supported",
        "requires_online_result": False,
        "computed_in_phase_3": False,
    },
]


ABLATION_DIMENSIONS: list[dict[str, Any]] = [
    {
        "dimension_id": "without_rule_matching",
        "status": "planned_preview_only",
        "execution_allowed": False,
        "default_state_already_active": False,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": ["Planned for controlled evaluation only; normal admin flow keeps rule matching enabled."],
    },
    {
        "dimension_id": "without_evidence_retrieval",
        "status": "planned_preview_only",
        "execution_allowed": False,
        "default_state_already_active": False,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": ["Planned for controlled evaluation only; normal admin flow keeps evidence retrieval enabled."],
    },
    {
        "dimension_id": "without_dynamic_state",
        "status": "planned_preview_only",
        "execution_allowed": False,
        "default_state_already_active": False,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": ["Planned for controlled evaluation only; this adapter does not run dynamic-state variants."],
    },
    {
        "dimension_id": "without_safety_checker",
        "status": "planned_preview_only",
        "execution_allowed": False,
        "default_state_already_active": False,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": [
            "Safety checker is mandatory in normal demo flow; this dimension is for controlled ablation analysis only."
        ],
    },
    {
        "dimension_id": "without_hitl",
        "status": "planned_preview_only",
        "execution_allowed": False,
        "default_state_already_active": False,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": ["HITL boundary remains active in the admin workflow and is not bypassed by this adapter."],
    },
    {
        "dimension_id": "without_agent_brain_llm",
        "status": "preview_supported",
        "execution_allowed": False,
        "default_state_already_active": True,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": [
            "LLM briefing is disabled by default, so this state is already active in the admin path."
        ],
    },
    {
        "dimension_id": "deterministic_only",
        "status": "preview_supported",
        "execution_allowed": False,
        "default_state_already_active": True,
        "ablation_execution_allowed_in_phase_3": False,
        "notes": ["The admin path remains deterministic by default; this adapter does not execute ablation runs."],
    },
]


SCENARIO_MATRIX_PREVIEW: dict[str, Any] = {
    "preview_only": True,
    "scenario_matrix_executed": False,
    "coverage_axes": [
        "incident_type",
        "location_type",
        "occupant_status",
        "evacuation_uncertainty",
        "power_isolation_status",
        "smoke_spread",
        "dynamic_state_freshness",
        "hitl_requirement",
    ],
    "example_scenario_types": [
        "shopping_mall_electrical_room_fire",
        "warehouse_smoke_spread",
        "residential_trapped_occupants",
    ],
}


DEFERRED_SCOPE = [
    "full_benchmark_execution",
    "full_scenario_matrix_execution",
    "full_ablation_execution",
    "experiment_database_write",
    "report_directory_database_creation",
    "online_result_metric_binding",
    "cross_module_result_links",
]


def _safe_relative_candidate(repo_root: Path, relative_path: str) -> Path | None:
    candidate = (repo_root / relative_path).resolve()
    try:
        candidate.relative_to(repo_root)
    except ValueError:
        return None
    return candidate


def _entrypoint_preview(repo_root: Path, candidates: list[str]) -> list[dict[str, Any]]:
    preview: list[dict[str, Any]] = []
    for relative_path in candidates:
        candidate = _safe_relative_candidate(repo_root, relative_path)
        preview.append(
            {
                "path": relative_path,
                "exists": bool(candidate and candidate.is_file()),
            }
        )
    return preview


def _available_component(repo_root: Path, component_id: str, candidates: list[str]) -> dict[str, Any]:
    preview = _entrypoint_preview(repo_root, candidates)
    entrypoints = [entry["path"] for entry in preview if entry["exists"]]
    notes: list[str] = []
    if component_id == "capability_map" and entrypoints:
        notes.append("Exposed by build_capability_map() in the admin control panel.")
    if component_id == "data_browser_adapter" and entrypoints:
        notes.append("Read-only data asset summary adapter is available from Phase 2.")
    if not entrypoints:
        notes.append("No matching entrypoint found.")
    return {
        "available": bool(entrypoints),
        "mode": "preview" if entrypoints else "deferred",
        "entrypoints": entrypoints,
        "notes": notes,
    }


def build_evaluation_preview(repo_root: Path) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    available_components = {
        component_id: _available_component(repo_root, component_id, candidates)
        for component_id, candidates in EVALUATION_ENTRYPOINT_CANDIDATES.items()
    }
    entrypoint_preview = {
        component_id: _entrypoint_preview(repo_root, candidates)
        for component_id, candidates in EVALUATION_ENTRYPOINT_CANDIDATES.items()
    }
    warnings = [
        f"No matching entrypoint found for {component_id}."
        for component_id, component in available_components.items()
        if not component["available"]
    ]

    return {
        "stage": "admin_evaluation_preview_adapter_v1",
        "preview_only": True,
        "read_only": True,
        "research_demo_only": True,
        "demo_mode": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "crawler_started": False,
        "scheduler_started": False,
        "evaluation_executed": False,
        "scenario_matrix_executed": False,
        "ablation_executed": False,
        "experiment_database_written": False,
        "report_directory_database_created": False,
        "processed_assets_modified": False,
        "available_components": available_components,
        "entrypoint_preview": entrypoint_preview,
        "metrics_supported": [dict(metric) for metric in METRICS_SUPPORTED],
        "ablation_dimensions": [
            {
                **dimension,
                "notes": list(dimension["notes"]),
            }
            for dimension in ABLATION_DIMENSIONS
        ],
        "scenario_matrix_preview": {
            **SCENARIO_MATRIX_PREVIEW,
            "coverage_axes": list(SCENARIO_MATRIX_PREVIEW["coverage_axes"]),
            "example_scenario_types": list(SCENARIO_MATRIX_PREVIEW["example_scenario_types"]),
        },
        "deferred_scope": list(DEFERRED_SCOPE),
        "warnings": warnings,
    }
