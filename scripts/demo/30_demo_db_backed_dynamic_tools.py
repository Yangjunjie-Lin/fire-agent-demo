from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fire_agent_demo.agent.secure_orchestrator import (  # noqa: E402
    DEFAULT_SCENARIO,
    run_secure_full_pipeline_demo,
)
from fire_agent_demo.dynamic_state.schema import DEFAULT_DYNAMIC_STATE_DB_PATH  # noqa: E402
from fire_agent_demo.dynamic_state.seed import seed_dynamic_state_demo_db  # noqa: E402
from fire_agent_demo.dynamic_state.simulator import (  # noqa: E402
    apply_fireground_update_scenario,
)


DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "data" / "processed" / "audit" / "db_backed_dynamic_tools_demo.jsonl"
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def _get_result(tool_results: dict[str, Any], tool_name: str, item_id: str) -> dict[str, Any]:
    result = (
        tool_results.get("tool_results", {})
        .get(tool_name, {})
        .get("results", {})
        .get(item_id, {})
    )
    return result if isinstance(result, dict) else {}


def reset_file(path: Path) -> None:
    if path.exists():
        path.unlink()


def main() -> None:
    _configure_utf8_stdout()

    db_path = DEFAULT_DYNAMIC_STATE_DB_PATH
    reset_file(db_path)
    reset_file(DEFAULT_AUDIT_PATH)

    seed_dynamic_state_demo_db(db_path)
    updates = apply_fireground_update_scenario(db_path)

    result = run_secure_full_pipeline_demo(
        scenario=DEFAULT_SCENARIO,
        approve_all=True,
        audit_path=DEFAULT_AUDIT_PATH,
        dynamic_state_backend="sqlite",
        dynamic_state_db_path=db_path,
    )

    agent_pipeline = result.get("agent_pipeline", {})
    behavior = agent_pipeline.get("behavior", {})
    tool_results = behavior.get("tool_results", {})
    safety = agent_pipeline.get("safety_checker", {})
    final_response = agent_pipeline.get("final_response_composer", {})

    print("DB-backed Dynamic Tools Secure Pipeline Demo")
    print("=" * 48)
    print(f"dynamic_state_db_path: {db_path}")
    print(f"applied_update_count: {len(updates)}")
    print(f"tool_results.stage: {tool_results.get('stage')}")
    print(f"tool_results.tool_mode: {tool_results.get('tool_mode')}")
    print(f"tool_results.dynamic_state_backend: {tool_results.get('dynamic_state_backend')}")
    print(f"tool_results.state_source: {tool_results.get('state_source')}")
    print(f"tool_results.snapshot_id: {tool_results.get('snapshot_id')}")
    print(f"tool_results.executed_tools: {tool_results.get('executed_tools')}")
    print(f"tool_results.stale_warning_count: {len(tool_results.get('stale_data_warnings', []))}")
    print(f"tool_results.dynamic_risk_signals: {tool_results.get('dynamic_risk_signals')}")
    print("")

    west_route = _get_result(tool_results, "get_route_status", "west_evacuation_route")
    smoke_exhaust = _get_result(
        tool_results,
        "get_equipment_status",
        "smoke_exhaust_system",
    )
    sprinkler = _get_result(tool_results, "get_equipment_status", "sprinkler_system")
    occupant_zone = _get_result(
        tool_results,
        "get_occupancy_status",
        "occupant_zone_3F_east",
    )
    medical_team = _get_result(tool_results, "get_resource_status", "medical_team")
    search_and_rescue_team = _get_result(
        tool_results,
        "get_resource_status",
        "search_and_rescue_team",
    )
    evacuation_team = _get_result(tool_results, "get_resource_status", "evacuation_team")
    fire_response_team = _get_result(
        tool_results,
        "get_resource_status",
        "fire_response_team",
    )
    smoke_control_team = _get_result(
        tool_results,
        "get_resource_status",
        "smoke_control_team",
    )
    incident_commander = _get_result(
        tool_results,
        "get_resource_status",
        "incident_commander",
    )

    print("Selected status summary")
    print("-" * 48)
    print(f"west_evacuation_route.status: {west_route.get('status')}")
    print(f"smoke_exhaust_system.status: {smoke_exhaust.get('status')}")
    print(f"sprinkler_system.status: {sprinkler.get('status')}")
    print(f"occupant_zone_3F_east.status: {occupant_zone.get('status')}")
    print(
        "occupant_zone_3F_east.trapped_people_estimate: "
        f"{occupant_zone.get('trapped_people_estimate')}"
    )
    print(f"medical_team.status: {medical_team.get('status')}")
    print(f"search_and_rescue_team.status: {search_and_rescue_team.get('status')}")
    print(f"evacuation_team.status: {evacuation_team.get('status')}")
    print(f"fire_response_team.status: {fire_response_team.get('status')}")
    print(f"smoke_control_team.status: {smoke_control_team.get('status')}")
    print(f"incident_commander.status: {incident_commander.get('status')}")
    print("")

    print("Selected DB-backed states")
    print("-" * 48)
    print("west_evacuation_route: " + safe_json(west_route))
    print("smoke_exhaust_system: " + safe_json(smoke_exhaust))
    print("sprinkler_system: " + safe_json(sprinkler))
    print("occupant_zone_3F_east: " + safe_json(occupant_zone))
    print("medical_team: " + safe_json(medical_team))
    print("search_and_rescue_team: " + safe_json(search_and_rescue_team))
    print("evacuation_team: " + safe_json(evacuation_team))
    print("fire_response_team: " + safe_json(fire_response_team))
    print("")
    print("Pipeline gates")
    print("-" * 48)
    print(f"safety_checker.status: {safety.get('status')}")
    print(f"final_response_composer.final_status: {final_response.get('final_status')}")
    print(
        "final_response_composer.real_world_execution_allowed: "
        f"{final_response.get('real_world_execution_allowed')}"
    )
    print(f"audit.valid: {(result.get('audit') or {}).get('valid')}")


if __name__ == "__main__":
    main()
