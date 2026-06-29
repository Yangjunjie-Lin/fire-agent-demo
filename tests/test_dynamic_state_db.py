from __future__ import annotations

from datetime import datetime, timedelta, timezone
import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.dynamic_state.database import (  # noqa: E402
    get_latest_state,
    init_dynamic_state_db,
    list_latest_states,
    list_state_events,
    update_latest_state,
    upsert_entity,
)
from fire_agent_demo.dynamic_state.seed import seed_dynamic_state_demo_db  # noqa: E402
from fire_agent_demo.dynamic_state.simulator import (  # noqa: E402
    apply_fireground_update_scenario,
)
from fire_agent_demo.dynamic_state.tools import (  # noqa: E402
    get_equipment_status,
    get_occupancy_status,
    get_route_status,
    get_sensor_status,
)


class TestDynamicStateDb(unittest.TestCase):
    def test_init_upsert_update_and_event_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "dynamic_state.sqlite"
            now = datetime(2026, 6, 29, 6, 0, tzinfo=timezone.utc)

            init_dynamic_state_db(db_path)
            upsert_entity(
                db_path,
                "west_evacuation_route",
                "route",
                "West evacuation route",
                location="3F west",
                criticality="critical",
            )
            update_latest_state(
                db_path,
                "west_evacuation_route",
                "available",
                value={"direction": "west"},
                confidence=0.65,
                observed_at=now - timedelta(minutes=10),
                source="unit_test",
            )

            state = get_latest_state(
                db_path,
                "west_evacuation_route",
                max_age_seconds=300,
                now=now,
            )

            self.assertEqual(state["status"], "available")
            self.assertEqual(state["freshness"], "stale")
            self.assertTrue(state["is_stale"])
            self.assertEqual(state["value"]["direction"], "west")

            update_latest_state(
                db_path,
                "west_evacuation_route",
                "blocked",
                value={"blocked_reason": "smoke"},
                confidence=0.9,
                observed_at=now,
                source="unit_test",
            )

            updated = get_latest_state(
                db_path,
                "west_evacuation_route",
                max_age_seconds=300,
                now=now,
            )

            self.assertEqual(updated["status"], "blocked")
            self.assertEqual(updated["freshness"], "fresh")
            self.assertFalse(updated["is_stale"])

            events = list_state_events(db_path, entity_id="west_evacuation_route")
            self.assertEqual(len(events), 2)
            self.assertEqual(events[0]["previous_status"], "available")
            self.assertEqual(events[0]["new_status"], "blocked")

    def test_seed_and_simulated_updates_change_tool_results(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "dynamic_state.sqlite"
            now = datetime(2026, 6, 29, 6, 0, tzinfo=timezone.utc)

            seed_dynamic_state_demo_db(db_path, now=now)

            initial_states = list_latest_states(db_path, now=now)
            self.assertGreaterEqual(len(initial_states), 7)

            west_before = get_route_status(
                "west_evacuation_route",
                db_path=db_path,
                now=now,
            )["result"]
            smoke_before = get_equipment_status(
                "smoke_exhaust_system",
                db_path=db_path,
                now=now,
            )["result"]
            occupants_before = get_occupancy_status(
                "occupant_zone_3F_east",
                db_path=db_path,
                now=now,
            )["result"]

            self.assertEqual(west_before["status"], "available")
            self.assertEqual(west_before["freshness"], "stale")
            self.assertEqual(smoke_before["status"], "unknown")
            self.assertEqual(smoke_before["freshness"], "stale")
            self.assertEqual(occupants_before["status"], "possible")
            self.assertEqual(occupants_before["freshness"], "fresh")

            updates = apply_fireground_update_scenario(db_path, now=now)
            self.assertEqual(len(updates), 5)

            west_after = get_route_status(
                "west_evacuation_route",
                db_path=db_path,
                now=now,
            )["result"]
            smoke_after = get_equipment_status(
                "smoke_exhaust_system",
                db_path=db_path,
                now=now,
            )["result"]
            sprinkler_after = get_equipment_status(
                "sprinkler_system",
                db_path=db_path,
                now=now,
            )["result"]
            occupants_after = get_occupancy_status(
                "occupant_zone_3F_east",
                db_path=db_path,
                now=now,
            )["result"]
            sensor_after = get_sensor_status(
                "3F_electrical_room",
                db_path=db_path,
                now=now,
            )["result"]

            self.assertEqual(west_after["status"], "blocked")
            self.assertEqual(west_after["freshness"], "fresh")
            self.assertEqual(smoke_after["status"], "operational")
            self.assertEqual(sprinkler_after["status"], "failed")
            self.assertEqual(occupants_after["status"], "confirmed")
            self.assertEqual(occupants_after["value"]["trapped_people_estimate"], 2)
            self.assertEqual(sensor_after["value"]["temperature_c"], 82)

            events = list_state_events(db_path, limit=20)
            self.assertGreaterEqual(len(events), 12)

    def test_tool_wrapper_reports_type_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "dynamic_state.sqlite"
            now = datetime(2026, 6, 29, 6, 0, tzinfo=timezone.utc)

            seed_dynamic_state_demo_db(db_path, now=now)

            response = get_route_status(
                "smoke_exhaust_system",
                db_path=db_path,
                now=now,
            )

            self.assertEqual(response["status"], "type_mismatch")
            self.assertEqual(response["expected_entity_type"], "route")
            self.assertEqual(response["actual_entity_type"], "equipment")
            self.assertEqual(response["entity_type"], "equipment")
            self.assertEqual(response["result"]["entity_type"], "equipment")


if __name__ == "__main__":
    unittest.main()
