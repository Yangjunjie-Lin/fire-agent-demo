import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.events.threshold_event_simulation import (  # noqa: E402
    build_behavior_payload_from_snapshot,
    detect_event_candidates,
    run_event_triggered_agent_demo,
    run_threshold_event_simulation,
)


class TestThresholdEventSimulation(unittest.TestCase):
    def base_snapshot(self):
        return {
            "timestamp": "2026-06-30T10:00:00+08:00",
            "building_name": "购物中心A",
            "building_type": "large_commercial_complex",
            "floor": "3F",
            "area_type": "electrical_room",
            "sensors": {
                "3F_electrical_room": {
                    "fire_detected": True,
                    "fire_type": "electrical_fire",
                    "temperature_c": 42,
                    "smoke_level": "normal",
                    "smoke_density": "normal",
                    "confidence": 0.8,
                    "is_stale": False,
                }
            },
            "equipment": {
                "sprinkler_system": {
                    "status": "available",
                    "confidence": 0.7,
                    "is_stale": False,
                }
            },
            "routes": {
                "east_evacuation_route": {
                    "route_id": "east_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "east",
                    "status": "available",
                    "confidence": 0.9,
                    "is_stale": False,
                }
            },
            "resources": {},
            "occupancy": {},
        }

    def test_temperature_threshold_creates_event_candidate(self):
        snapshot = self.base_snapshot()
        snapshot["sensors"]["3F_electrical_room"]["temperature_c"] = 75

        events = detect_event_candidates(snapshot, step_index=1)

        event_types = {event["event_type"] for event in events}

        self.assertIn("temperature_spike_event", event_types)

    def test_rapid_temperature_rise_creates_event_candidate(self):
        previous_snapshot = self.base_snapshot()
        current_snapshot = self.base_snapshot()
        current_snapshot["timestamp"] = "2026-06-30T10:02:00+08:00"
        current_snapshot["sensors"]["3F_electrical_room"]["temperature_c"] = 68

        events = detect_event_candidates(
            snapshot=current_snapshot,
            previous_snapshot=previous_snapshot,
            step_index=2,
        )

        event_types = {event["event_type"] for event in events}

        self.assertIn("rapid_temperature_rise_event", event_types)

    def test_multi_source_anomaly_creates_suspected_fire_incident(self):
        previous_snapshot = self.base_snapshot()
        current_snapshot = self.base_snapshot()
        current_snapshot["sensors"]["3F_electrical_room"]["temperature_c"] = 82
        current_snapshot["sensors"]["3F_electrical_room"]["smoke_level"] = "high"
        current_snapshot["sensors"]["3F_electrical_room"]["smoke_density"] = "high"
        current_snapshot["equipment"]["sprinkler_system"]["status"] = "failed"

        events = detect_event_candidates(
            snapshot=current_snapshot,
            previous_snapshot=previous_snapshot,
            step_index=2,
        )

        suspected_events = [
            event
            for event in events
            if event["event_type"] == "suspected_fire_incident_event"
        ]

        self.assertEqual(len(suspected_events), 1)
        self.assertEqual(suspected_events[0]["severity"], "critical")
        self.assertTrue(suspected_events[0]["requires_agent_rerun"])

    def test_possible_occupancy_is_not_confirmed_event(self):
        snapshot = self.base_snapshot()
        snapshot["occupancy"]["occupant_zone_3F_east"] = {
            "zone_id": "occupant_zone_3F_east",
            "status": "possible",
            "confidence": 0.75,
            "is_stale": False,
        }

        events = detect_event_candidates(snapshot, step_index=1)

        event_types = {event["event_type"] for event in events}

        self.assertIn("possible_life_safety_event", event_types)
        self.assertNotIn("confirmed_life_safety_event", event_types)

    def test_build_behavior_payload_contains_tool_results(self):
        snapshot = self.base_snapshot()
        snapshot["routes"]["east_evacuation_route"]["status"] = "blocked"
        snapshot["occupancy"]["occupant_zone_3F_east"] = {
            "zone_id": "occupant_zone_3F_east",
            "status": "possible",
            "confidence": 0.75,
            "is_stale": False,
        }

        events = detect_event_candidates(snapshot, step_index=1)
        payload = build_behavior_payload_from_snapshot(snapshot, events)

        self.assertIn("structured_incident", payload)
        self.assertIn("tool_results", payload)
        self.assertTrue(
            payload["structured_incident"]["route_status"]["has_blocked_route"]
        )
        self.assertTrue(
            payload["structured_incident"]["incident"]["people_status"][
                "possible_trapped_people"
            ]
        )

    def test_event_triggered_agent_demo_runs_to_safety_checker(self):
        snapshot_1 = self.base_snapshot()

        snapshot_2 = self.base_snapshot()
        snapshot_2["timestamp"] = "2026-06-30T10:02:00+08:00"
        snapshot_2["sensors"]["3F_electrical_room"]["temperature_c"] = 82
        snapshot_2["sensors"]["3F_electrical_room"]["smoke_level"] = "high"
        snapshot_2["sensors"]["3F_electrical_room"]["smoke_density"] = "high"
        snapshot_2["equipment"]["sprinkler_system"]["status"] = "failed"
        snapshot_2["routes"]["east_evacuation_route"]["status"] = "blocked"
        snapshot_2["occupancy"]["occupant_zone_3F_east"] = {
            "zone_id": "occupant_zone_3F_east",
            "status": "possible",
            "confidence": 0.75,
            "is_stale": False,
        }

        result = run_event_triggered_agent_demo([snapshot_1, snapshot_2])

        self.assertEqual(
            result["stage"],
            "threshold_event_triggered_agent_demo_v1",
        )
        self.assertIn("event_simulation", result)
        self.assertIn("agent_brain", result)
        self.assertIn("safety_checker", result)

        self.assertGreater(
            result["event_simulation"]["event_summary"]["event_count"],
            0,
        )
        self.assertIn("risk_assessment", result["agent_brain"])
        self.assertIn("decision_gate", result["agent_brain"])
        self.assertTrue(result["safety_checker"]["requires_human_confirmation"])


if __name__ == "__main__":
    unittest.main()