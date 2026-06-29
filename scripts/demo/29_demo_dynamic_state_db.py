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


from fire_agent_demo.dynamic_state.database import (  # noqa: E402
    list_latest_states,
    list_state_events,
)
from fire_agent_demo.dynamic_state.schema import DEFAULT_DYNAMIC_STATE_DB_PATH  # noqa: E402
from fire_agent_demo.dynamic_state.seed import seed_dynamic_state_demo_db  # noqa: E402
from fire_agent_demo.dynamic_state.simulator import (  # noqa: E402
    apply_fireground_update_scenario,
)
from fire_agent_demo.dynamic_state.tools import (  # noqa: E402
    get_equipment_status,
    get_occupancy_status,
    get_resource_status,
    get_route_status,
    get_sensor_status,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, default=str)


def print_states(title: str, db_path: Path) -> None:
    print(f"\n=== {title} ===\n")
    for state in list_latest_states(db_path):
        print(
            f"{state['entity_id']}: "
            f"status={state['status']} "
            f"freshness={state['freshness']} "
            f"confidence={state['confidence']}"
        )
        if state.get("value"):
            print(f"  value={safe_json(state['value'])}")


def print_tool_query(title: str, payload: dict[str, Any]) -> None:
    print(f"\n--- {title} ---")
    result = payload.get("result", {})
    print(
        f"{payload.get('tool')}({payload.get('entity_id')}): "
        f"status={result.get('status')} "
        f"freshness={result.get('freshness')} "
        f"confidence={result.get('confidence')}"
    )
    print(safe_json(result.get("value", {})))


def main() -> None:
    _configure_utf8_stdout()

    db_path = DEFAULT_DYNAMIC_STATE_DB_PATH
    if db_path.exists():
        db_path.unlink()

    seed_dynamic_state_demo_db(db_path)

    print(f"Dynamic state DB: {db_path}")
    print_states("Initial Dynamic State", db_path)

    print("\n=== Tool Query Before Update ===")
    print_tool_query(
        "West route",
        get_route_status("west_evacuation_route", db_path=db_path),
    )
    print_tool_query(
        "Smoke exhaust system",
        get_equipment_status("smoke_exhaust_system", db_path=db_path),
    )
    print_tool_query(
        "Occupant zone",
        get_occupancy_status("occupant_zone_3F_east", db_path=db_path),
    )
    print_tool_query(
        "Medical team",
        get_resource_status("medical_team", db_path=db_path),
    )
    print_tool_query(
        "Search and rescue team",
        get_resource_status("search_and_rescue_team", db_path=db_path),
    )

    print("\n=== Apply Simulated Updates ===\n")
    for update in apply_fireground_update_scenario(db_path):
        print(
            f"{update['entity_id']}: "
            f"{update['previous_hint']} -> {update['new_status']}"
        )

    print("\n=== Tool Query After Update ===")
    print_tool_query(
        "West route",
        get_route_status("west_evacuation_route", db_path=db_path),
    )
    print_tool_query(
        "Smoke exhaust system",
        get_equipment_status("smoke_exhaust_system", db_path=db_path),
    )
    print_tool_query(
        "Sprinkler system",
        get_equipment_status("sprinkler_system", db_path=db_path),
    )
    print_tool_query(
        "Occupant zone",
        get_occupancy_status("occupant_zone_3F_east", db_path=db_path),
    )
    print_tool_query(
        "Electrical room sensor",
        get_sensor_status("3F_electrical_room", db_path=db_path),
    )
    print_tool_query(
        "Medical team",
        get_resource_status("medical_team", db_path=db_path),
    )
    print_tool_query(
        "Search and rescue team",
        get_resource_status("search_and_rescue_team", db_path=db_path),
    )
    print_tool_query(
        "Evacuation team",
        get_resource_status("evacuation_team", db_path=db_path),
    )
    print_tool_query(
        "Fire response team",
        get_resource_status("fire_response_team", db_path=db_path),
    )

    print_states("Latest Dynamic State After Update", db_path)

    print("\n=== Event Log ===\n")
    for event in reversed(list_state_events(db_path, limit=40)):
        print(
            f"#{event['event_id']} {event['entity_id']}: "
            f"{event['previous_status']} -> {event['new_status']} "
            f"({event['event_type']})"
        )


if __name__ == "__main__":
    main()
