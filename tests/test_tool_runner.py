from __future__ import annotations

from datetime import datetime, timezone
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.scenario_parser import parse_incident
from fire_agent_demo.dynamic_state.seed import seed_dynamic_state_demo_db
from fire_agent_demo.dynamic_state.simulator import apply_fireground_update_scenario
from fire_agent_demo.tool_runner import run_tools


class TestToolRunner(unittest.TestCase):
    def test_runs_mock_tools_for_high_risk_fire(self) -> None:
        incident = parse_incident(
            "购物中心A三楼电气间起火，现场浓烟较大，"
            "疑似有人被困，东侧疏散通道被杂物堵塞。"
        )

        result = run_tools(incident)

        self.assertEqual(result["stage"], "tool_runner_v3")
        self.assertEqual(result["tool_mode"], "mock_dynamic_tools_with_state_store_and_dynamic_kg")
        
        self.assertIn("dynamic_kg_update", result)
        self.assertEqual(
            result["dynamic_kg_update"]["stage"],
            "dynamic_kg_update_v1",
        )
        self.assertGreater(
            result["dynamic_kg_update"]["summary"]["node_count"],
            0,
        )

        self.assertIn("get_route_status", result["executed_tools"])
        self.assertIn("get_sensor_status", result["executed_tools"])
        self.assertIn("get_equipment_status", result["executed_tools"])
        self.assertIn("get_resource_status", result["executed_tools"])
        self.assertIn("get_occupancy_status", result["executed_tools"])

        route_results = result["tool_results"]["get_route_status"]["results"]
        self.assertEqual(
            route_results["east_evacuation_route"]["status"],
            "blocked",
        )

        sensor_results = result["tool_results"]["get_sensor_status"]["results"]
        sensor_state = next(iter(sensor_results.values()))

        self.assertTrue(sensor_state["fire_detected"])
        self.assertEqual(sensor_state["smoke_level"], "high")

        equipment_results = result["tool_results"]["get_equipment_status"]["results"]
        self.assertEqual(
            equipment_results["power_cutoff"]["status"],
            "recommended_check",
        )

        resource_results = result["tool_results"]["get_resource_status"]["results"]
        self.assertEqual(
            resource_results["medical_team"]["status"],
            "standby_required",
        )
        self.assertEqual(
            resource_results["evacuation_team"]["status"],
            "dispatch_required",
        )

        occupancy_results = result["tool_results"]["get_occupancy_status"]["results"]
        self.assertEqual(
            occupancy_results["occupant_zone_3F_east"]["status"],
            "possible",
        )

        self.assertIn("route_blocked_confirmed", result["dynamic_risk_signals"])
        self.assertIn("high_smoke_confirmed", result["dynamic_risk_signals"])
        self.assertIn("electrical_equipment_risk", result["dynamic_risk_signals"])
        self.assertIn("possible_rescue_required", result["dynamic_risk_signals"])
        self.assertTrue(result["requires_human_confirmation"])

    def test_handles_unknown_tools(self) -> None:
        incident = {
            "tool_queries": [
                "get_route_status",
                "unknown_tool",
            ],
            "route_status": {
                "has_blocked_route": False,
                "blocked_routes": [],
            },
            "incident": {
                "fire_detected": False,
                "smoke_level": "none",
                "fire_type": "unknown",
                "people_status": {
                    "possible_trapped_people": False,
                },
            },
            "human_confirmation_required": False,
        }

        result = run_tools(
            incident,
            dynamic_state={
                "snapshot_id": "unit_test_empty_state",
                "routes": {},
                "sensors": {},
                "equipment": {},
                "resources": {},
                "occupancy": {},
                "_source_file": "unit_test",
            },
        )

        self.assertIn("get_route_status", result["executed_tools"])
        self.assertIn("unknown_tool", result["missing_tools"])
        self.assertFalse(result["requires_human_confirmation"])

    def test_no_requested_tools_returns_empty_results(self) -> None:
        incident = {
            "tool_queries": [],
            "route_status": {
                "has_blocked_route": False,
                "blocked_routes": [],
            },
            "incident": {
                "fire_detected": False,
                "smoke_level": "none",
                "fire_type": "unknown",
                "people_status": {
                    "possible_trapped_people": False,
                },
            },
            "human_confirmation_required": False,
        }

        result = run_tools(incident)

        self.assertEqual(result["executed_tools"], [])
        self.assertEqual(result["missing_tools"], [])
        self.assertEqual(result["tool_results"], {})
        self.assertEqual(result["dynamic_risk_signals"], [])
        self.assertFalse(result["requires_human_confirmation"])
        
    def test_detects_stale_dynamic_state(self) -> None:
        incident = parse_incident(
            "购物中心A三楼电气间起火，现场浓烟较大，"
            "疑似有人被困，东侧疏散通道被杂物堵塞。"
        )

        dynamic_state = {
            "snapshot_id": "stale_test_state",
            "routes": {
                "west_evacuation_route": {
                    "route_id": "west_evacuation_route",
                    "route_type": "evacuation_route",
                    "direction": "west",
                    "status": "available",
                    "source": "unit_test_state",
                    "confidence": 0.6,
                    "updated_at": "2026-01-01T00:00:00+00:00",
                    "ttl_seconds": 60,
                }
            },
            "sensors": {},
            "equipment": {},
            "resources": {},
            "occupancy": {},
            "_source_file": "unit_test",
        }

        result = run_tools(
            incident,
            dynamic_state=dynamic_state,
        )

        self.assertEqual(result["stage"], "tool_runner_v3")
        self.assertGreater(len(result["stale_data_warnings"]), 0)

        stale_item_ids = {
            warning["item_id"]
            for warning in result["stale_data_warnings"]
        }

        self.assertIn("west_evacuation_route", stale_item_ids)
        self.assertTrue(result["requires_human_confirmation"])

    def test_collects_stale_occupancy_signal(self) -> None:
        incident = {
            "tool_queries": ["get_occupancy_status"],
            "route_status": {
                "has_blocked_route": False,
                "blocked_routes": [],
            },
            "building": {
                "floor": "3F",
                "area": {
                    "type": "east",
                },
            },
            "incident": {
                "fire_detected": True,
                "smoke_level": "high",
                "fire_type": "electrical_fire",
                "people_status": {
                    "possible_trapped_people": True,
                },
            },
            "human_confirmation_required": True,
        }
        dynamic_state = {
            "snapshot_id": "stale_occupancy_state",
            "routes": {},
            "sensors": {},
            "equipment": {},
            "resources": {},
            "occupancy": {
                "occupant_zone_3F_east": {
                    "zone_id": "occupant_zone_3F_east",
                    "status": "confirmed",
                    "trapped_people_estimate": 2,
                    "source": "unit_test_state",
                    "confidence": 0.7,
                    "updated_at": "2026-01-01T00:00:00+00:00",
                    "ttl_seconds": 60,
                }
            },
            "_source_file": "unit_test",
        }

        result = run_tools(
            incident,
            dynamic_state=dynamic_state,
        )

        self.assertIn("occupancy_status_stale", result["dynamic_risk_signals"])
        self.assertIn(
            "stale_confirmed_occupancy_requires_verification",
            result["dynamic_risk_signals"],
        )
        self.assertNotIn("trapped_people_confirmed", result["dynamic_risk_signals"])
        self.assertNotIn(
            "trapped_people_count_confirmed",
            result["dynamic_risk_signals"],
        )

        stale_item_ids = {
            warning["item_id"]
            for warning in result["stale_data_warnings"]
        }
        self.assertIn("occupant_zone_3F_east", stale_item_ids)

    def test_run_tools_can_read_sqlite_dynamic_state(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "dynamic_state.sqlite"
            now = datetime(2026, 6, 29, 6, 0, tzinfo=timezone.utc)

            seed_dynamic_state_demo_db(db_path, now=now)
            apply_fireground_update_scenario(db_path, now=now)

            incident = {
                "tool_queries": [
                    "get_route_status",
                    "get_sensor_status",
                    "get_equipment_status",
                    "get_resource_status",
                    "get_occupancy_status",
                ],
                "route_status": {
                    "has_blocked_route": True,
                    "blocked_routes": [
                        {
                            "route_id": "east_evacuation_route",
                            "route_type": "evacuation_route",
                            "direction": "east",
                            "blocked_reason": "debris",
                            "raw_mention": "east route blocked",
                        }
                    ],
                },
                "building": {
                    "floor": "3F",
                    "area": {
                        "type": "electrical_room",
                    },
                },
                "incident": {
                    "fire_detected": True,
                    "smoke_level": "high",
                    "fire_type": "electrical_fire",
                    "people_status": {
                        "possible_trapped_people": True,
                    },
                },
                "human_confirmation_required": True,
            }

            result = run_tools(
                incident,
                dynamic_state_backend="sqlite",
                dynamic_state_db_path=db_path,
                now=now,
            )

            self.assertEqual(result["stage"], "tool_runner_v3")
            self.assertEqual(result["dynamic_state_backend"], "sqlite")
            self.assertEqual(
                result["tool_mode"],
                "sqlite_dynamic_tools_with_state_store_and_dynamic_kg",
            )
            self.assertEqual(result["state_source"], str(db_path))

            route_results = result["tool_results"]["get_route_status"]["results"]
            west_route = route_results["west_evacuation_route"]
            self.assertEqual(west_route["status"], "blocked")
            self.assertEqual(west_route["source"], "sqlite_dynamic_state")
            self.assertFalse(west_route["is_stale"])

            equipment_results = result["tool_results"]["get_equipment_status"]["results"]
            self.assertEqual(
                equipment_results["smoke_exhaust_system"]["status"],
                "operational",
            )
            self.assertEqual(
                equipment_results["sprinkler_system"]["status"],
                "failed",
            )
            self.assertEqual(
                equipment_results["sprinkler_system"]["source"],
                "sqlite_dynamic_state",
            )

            resource_results = result["tool_results"]["get_resource_status"]["results"]
            self.assertEqual(resource_results["medical_team"]["status"], "dispatched")
            self.assertEqual(
                resource_results["search_and_rescue_team"]["status"],
                "ready",
            )
            self.assertEqual(
                resource_results["evacuation_team"]["status"],
                "dispatched",
            )
            self.assertEqual(
                resource_results["fire_response_team"]["status"],
                "on_scene",
            )
            self.assertEqual(
                resource_results["medical_team"]["source"],
                "sqlite_dynamic_state",
            )
            self.assertEqual(
                resource_results["search_and_rescue_team"]["source"],
                "sqlite_dynamic_state",
            )
            self.assertEqual(
                resource_results["medical_team"]["team_type"],
                "medical",
            )

            occupancy_results = result["tool_results"]["get_occupancy_status"][
                "results"
            ]
            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"]["status"],
                "confirmed",
            )
            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"][
                    "trapped_people_estimate"
                ],
                2,
            )
            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"]["source"],
                "sqlite_dynamic_state",
            )

            self.assertIn(
                "medical_team_dispatched",
                result["dynamic_risk_signals"],
            )
            self.assertIn(
                "sar_team_ready",
                result["dynamic_risk_signals"],
            )
            self.assertIn(
                "fire_response_on_scene",
                result["dynamic_risk_signals"],
            )
            self.assertIn(
                "evacuation_team_dispatched",
                result["dynamic_risk_signals"],
            )
            self.assertIn(
                "trapped_people_confirmed",
                result["dynamic_risk_signals"],
            )
            self.assertIn(
                "trapped_people_count_confirmed",
                result["dynamic_risk_signals"],
            )
        
    


if __name__ == "__main__":
    unittest.main()
