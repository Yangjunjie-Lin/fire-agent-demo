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
from fire_agent_demo.dynamic_state.tools import (  # noqa: E402
    get_occupancy_status as get_db_occupancy_status,
)


DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "data" / "processed" / "audit" / "occupancy_dynamic_tool_demo.jsonl"
)
DEFAULT_OCCUPANCY_DB_PATH = DEFAULT_DYNAMIC_STATE_DB_PATH.with_name(
    "occupancy_dynamic_tool_demo.sqlite",
)
OCCUPANCY_ZONE_ID = "occupant_zone_3F_east"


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


def _find_action(agent_brain: dict[str, Any], action_id: str) -> dict[str, Any]:
    for action in agent_brain.get("candidate_actions", []):
        if isinstance(action, dict) and action.get("action_id") == action_id:
            return action

    return {}


def reset_file(path: Path) -> None:
    if path.exists():
        path.unlink()


def main() -> None:
    _configure_utf8_stdout()

    db_path = DEFAULT_OCCUPANCY_DB_PATH
    reset_file(db_path)
    reset_file(DEFAULT_AUDIT_PATH)

    seed_dynamic_state_demo_db(db_path)
    initial_occupancy = get_db_occupancy_status(OCCUPANCY_ZONE_ID, db_path=db_path)
    updates = apply_fireground_update_scenario(db_path)
    updated_occupancy = get_db_occupancy_status(OCCUPANCY_ZONE_ID, db_path=db_path)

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
    agent_brain = agent_pipeline.get("agent_brain", {})
    safety = agent_pipeline.get("safety_checker", {})
    final_response = agent_pipeline.get("final_response_composer", {})

    occupancy_state = _get_result(
        tool_results,
        "get_occupancy_status",
        OCCUPANCY_ZONE_ID,
    )
    rescue_action = _find_action(agent_brain, "ACT_RESCUE_PREPARE")

    print("Occupancy Dynamic Tool Secure Pipeline Demo")
    print("=" * 52)
    print(f"dynamic_state_db_path: {db_path}")
    print(f"applied_update_count: {len(updates)}")
    print(
        "db.before.occupant_zone_3F_east.status: "
        f"{initial_occupancy.get('result', {}).get('status')}"
    )
    print(
        "db.after.occupant_zone_3F_east.status: "
        f"{updated_occupancy.get('result', {}).get('status')}"
    )
    print("")

    print("Tool runner")
    print("-" * 52)
    print(f"tool_results.stage: {tool_results.get('stage')}")
    print(f"tool_results.tool_mode: {tool_results.get('tool_mode')}")
    print(f"tool_results.executed_tools: {tool_results.get('executed_tools')}")
    print(f"tool_results.dynamic_risk_signals: {tool_results.get('dynamic_risk_signals')}")
    print(f"tool_results.stale_warning_count: {len(tool_results.get('stale_data_warnings', []))}")
    print("")

    print("Occupancy state")
    print("-" * 52)
    print(f"{OCCUPANCY_ZONE_ID}.status: {occupancy_state.get('status')}")
    print(
        f"{OCCUPANCY_ZONE_ID}.trapped_people_estimate: "
        f"{occupancy_state.get('trapped_people_estimate')}"
    )
    print(f"{OCCUPANCY_ZONE_ID}.source: {occupancy_state.get('source')}")
    print(f"{OCCUPANCY_ZONE_ID}.is_stale: {occupancy_state.get('is_stale')}")
    print(f"{OCCUPANCY_ZONE_ID}: " + safe_json(occupancy_state))
    print("")

    print("Agent Brain confirmed rescue context")
    print("-" * 52)
    print(f"agent_brain.stage: {agent_brain.get('stage')}")
    print(
        "agent_brain.dynamic_state_used.occupancy.status: "
        f"{agent_brain.get('dynamic_state_used', {}).get('occupancy', {}).get(OCCUPANCY_ZONE_ID, {}).get('status')}"
    )
    print(
        "agent_brain.critical_findings: "
        f"{[item.get('finding_id') for item in agent_brain.get('critical_findings', []) if isinstance(item, dict)]}"
    )
    print(f"ACT_RESCUE_PREPARE.title: {rescue_action.get('title')}")
    print(f"ACT_RESCUE_PREPARE.targets: {rescue_action.get('targets')}")
    print(f"ACT_RESCUE_PREPARE.description: {rescue_action.get('description')}")
    print("")

    print("Pipeline gates")
    print("-" * 52)
    print(f"safety_checker.status: {safety.get('status')}")
    print(f"final_response_composer.final_status: {final_response.get('final_status')}")
    print(
        "final_response_composer.real_world_execution_allowed: "
        f"{final_response.get('real_world_execution_allowed')}"
    )
    print(f"audit.valid: {(result.get('audit') or {}).get('valid')}")


if __name__ == "__main__":
    main()
