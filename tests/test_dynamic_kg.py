from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.dynamic_kg import build_dynamic_kg_update
from fire_agent_demo.scenario_parser import parse_incident
from fire_agent_demo.tool_runner import run_tools


class TestDynamicKgUpdate(unittest.TestCase):
    def test_builds_dynamic_kg_from_tool_outputs(self) -> None:
        incident = parse_incident(
            "购物中心A三楼电气间起火，现场浓烟较大，"
            "疑似有人被困，东侧疏散通道被杂物堵塞。"
        )

        tool_result = run_tools(
            incident,
            dynamic_state={
                "snapshot_id": "unit_test_state",
                "routes": {},
                "sensors": {},
                "equipment": {},
                "resources": {},
                "occupancy": {},
                "_source_file": "unit_test",
            },
        )

        kg_update = tool_result["dynamic_kg_update"]

        self.assertEqual(kg_update["stage"], "dynamic_kg_update_v1")
        self.assertEqual(kg_update["graph_type"], "temporary_incident_state")
        self.assertEqual(kg_update["incident_node_id"], "incident:current")

        self.assertGreater(kg_update["summary"]["node_count"], 0)
        self.assertGreater(kg_update["summary"]["edge_count"], 0)

        node_ids = {node["id"] for node in kg_update["nodes"]}
        edge_relations = {edge["relation"] for edge in kg_update["edges"]}

        self.assertIn("incident:current", node_ids)
        self.assertIn("route:east_evacuation_route", node_ids)
        self.assertIn("equipment:power_cutoff", node_ids)
        self.assertIn("resource:medical_team", node_ids)
        self.assertIn("occupancy:occupant_zone_3f_east", node_ids)
        self.assertIn("risk_signal:route_blocked_confirmed", node_ids)

        self.assertIn("has_route_state", edge_relations)
        self.assertIn("has_sensor_state", edge_relations)
        self.assertIn("has_equipment_state", edge_relations)
        self.assertIn("has_resource_state", edge_relations)
        self.assertIn("has_occupancy_state", edge_relations)
        self.assertIn("has_dynamic_risk_signal", edge_relations)

    def test_dynamic_kg_records_stale_warnings(self) -> None:
        incident = parse_incident(
            "购物中心三楼起火，东侧疏散通道被杂物堵塞。"
        )

        tool_result = run_tools(
            incident,
            dynamic_state={
                "snapshot_id": "unit_test_stale_state",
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
            },
        )

        kg_update = tool_result["dynamic_kg_update"]

        self.assertGreater(
            kg_update["summary"]["stale_warning_count"],
            0,
        )

        node_types = {node["type"] for node in kg_update["nodes"]}
        edge_relations = {edge["relation"] for edge in kg_update["edges"]}

        self.assertIn("StaleDataWarning", node_types)
        self.assertIn("has_stale_warning", edge_relations)


if __name__ == "__main__":
    unittest.main()
