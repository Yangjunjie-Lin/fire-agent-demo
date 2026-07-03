from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
ADMIN_CONTROL_PANEL_PATH = REPO_ROOT / "scripts" / "admin" / "01_admin_control_panel_v2.py"
DEFAULT_SCENARIO = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
DEFAULT_OPERATOR = "Junjie"
DEFAULT_ADMIN_PASSWORD = "demo-admin"


def configure_import_paths() -> None:
    if str(SRC_DIR) not in sys.path:
        sys.path.insert(0, str(SRC_DIR))


def load_admin_module() -> Any:
    configure_import_paths()
    module_name = "fire_agent_demo_admin_control_panel_v2_for_smoke"
    if module_name in sys.modules:
        return sys.modules[module_name]

    spec = importlib.util.spec_from_file_location(module_name, ADMIN_CONTROL_PANEL_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load admin control panel: {ADMIN_CONTROL_PANEL_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def create_demo_app(
    *,
    operator: str = DEFAULT_OPERATOR,
    admin_password: str = DEFAULT_ADMIN_PASSWORD,
    write_runtime_records: bool = False,
) -> Any:
    module = load_admin_module()
    return module.create_app(
        operator,
        admin_password,
        runtime_dir=module.RUNTIME_DIR,
        write_runtime_records=write_runtime_records,
    )


def dump_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def add_demo_app_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--operator", default=DEFAULT_OPERATOR)
    parser.add_argument("--admin-password", default=DEFAULT_ADMIN_PASSWORD)
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    parser.add_argument("--review", default="pending", choices=("approved", "rejected", "pending"))
    parser.add_argument(
        "--runtime-write",
        action="store_true",
        help="Allow runtime JSONL audit records. Defaults to no runtime writes.",
    )
    parser.add_argument(
        "--no-runtime-write",
        action="store_false",
        dest="runtime_write",
        help="Keep runtime JSONL writing disabled.",
    )
    parser.set_defaults(runtime_write=False)


def safe_count(value: Any) -> int:
    return len(value) if isinstance(value, list) else 0


def build_online_result_summary(result: dict[str, Any]) -> dict[str, Any]:
    risk_assessment = result.get("risk_assessment") if isinstance(result.get("risk_assessment"), dict) else {}
    hitl_result = result.get("hitl_result") if isinstance(result.get("hitl_result"), dict) else {}
    safety_result = result.get("safety_result") if isinstance(result.get("safety_result"), dict) else {}
    final_response = (
        result.get("deterministic_final_response")
        if isinstance(result.get("deterministic_final_response"), dict)
        else {}
    )
    run_summary = result.get("run_summary") if isinstance(result.get("run_summary"), dict) else {}
    agent_output = result.get("agent_output") if isinstance(result.get("agent_output"), dict) else {}

    return {
        "stage": "smoke_online_incident_flow_summary_v1",
        "source_stage": result.get("stage"),
        "risk_level": risk_assessment.get("risk_level") or run_summary.get("risk_level"),
        "decision_gate": risk_assessment.get("decision_gate") or run_summary.get("decision_gate"),
        "safety_status": safety_result.get("status") or run_summary.get("safety_status"),
        "hitl_status": hitl_result.get("status") or run_summary.get("hitl_status"),
        "final_status": final_response.get("final_status") or run_summary.get("final_status"),
        "final_response_allowed": final_response.get("final_response_allowed")
        if "final_response_allowed" in final_response
        else run_summary.get("final_response_allowed"),
        "matched_rule_count": safe_count(result.get("matched_rules")),
        "evidence_result_count": safe_count(result.get("evidence_results")),
        "evidence_bundle_count": safe_count(result.get("evidence_bundles")),
        "candidate_action_count": safe_count(agent_output.get("candidate_actions")),
        "blocked_action_count": safe_count(agent_output.get("blocked_actions")),
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
    }

