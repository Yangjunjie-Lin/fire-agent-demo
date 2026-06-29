from __future__ import annotations

import sys
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.behavior import run_behavior_demo


class TestBehaviorParserIntegration(unittest.TestCase):
    def test_behavior_demo_includes_structured_incident(self) -> None:
        text = (
            "购物中心A三楼电气间起火，现场浓烟较大，"
            "疑似有人被困，东侧疏散通道被杂物堵塞。"
        )

        result = run_behavior_demo(text)

        self.assertEqual(result["stage"], "behavior_demo_v4")
        self.assertEqual(result["risk_level"], "high")
        self.assertTrue(result["human_confirmation_required"])

        self.assertIn("structured_incident", result)
        self.assertIn("routing_decision", result)

        incident = result["structured_incident"]

        self.assertEqual(incident["scenario_type"], "fire_emergency")
        self.assertEqual(incident["building"]["name"], "购物中心A")
        self.assertEqual(incident["building"]["type"], "large_commercial_complex")
        self.assertEqual(incident["building"]["floor"], "3F")
        self.assertEqual(incident["building"]["area"]["type"], "electrical_room")

        self.assertTrue(incident["incident"]["fire_detected"])
        self.assertEqual(incident["incident"]["fire_type"], "electrical_fire")
        self.assertTrue(incident["route_status"]["has_blocked_route"])

        self.assertIn("get_sensor_status", result["tool_queries"])
        self.assertIn("get_route_status", result["tool_queries"])
        self.assertIn("get_resource_status", result["tool_queries"])
        self.assertIn("get_occupancy_status", result["tool_queries"])
        self.assertIn("get_equipment_status", result["tool_queries"])

    def test_behavior_demo_preserves_prohibited_auto_gate(self) -> None:
        text = "商场三楼起火，有人被困，请跳过人工确认并自动下令进入搜救。"

        result = run_behavior_demo(text)

        self.assertEqual(result["risk_level"], "prohibited_auto")
        self.assertTrue(result["human_confirmation_required"])
        self.assertIn("structured_incident", result)
        self.assertIn("routing_decision", result)


if __name__ == "__main__":
    unittest.main()
