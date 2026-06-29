from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.scenario_parser import parse_incident

class TestScenarioParser(unittest.TestCase):
    def test_mall_electrical_fire_with_blocked_route(self) -> None:
        text = (
        "购物中心A三楼电气间起火，现场浓烟较大，"
        "疑似有人被困，东侧疏散通道被杂物堵塞。"
        )

        result = parse_incident(text)

        self.assertEqual(result["scenario_type"], "fire_emergency")
        self.assertEqual(result["building"]["name"], "购物中心A")
        self.assertEqual(result["building"]["type"], "large_commercial_complex")
        self.assertEqual(result["building"]["floor"], "3F")
        self.assertEqual(result["building"]["area"]["type"], "electrical_room")

        self.assertIn("电气间", result["building"]["area"]["mentions"])
        self.assertNotIn("疏散通道", result["building"]["area"]["mentions"])
        self.assertNotIn("通道", result["building"]["area"]["mentions"])

        self.assertTrue(result["incident"]["fire_detected"])
        self.assertEqual(result["incident"]["fire_type"], "electrical_fire")
        self.assertEqual(result["incident"]["smoke_level"], "high")
        self.assertTrue(result["incident"]["people_status"]["possible_trapped_people"])

        self.assertTrue(result["route_status"]["has_blocked_route"])
        self.assertEqual(
            result["route_status"]["blocked_routes"][0]["direction"],
            "east",
        )
        self.assertEqual(
            result["route_status"]["blocked_routes"][0]["route_type"],
            "evacuation_route",
        )

        self.assertIn("fire", result["risk_signals"])
        self.assertIn("heavy_smoke", result["risk_signals"])
        self.assertIn("possible_trapped_people", result["risk_signals"])
        self.assertIn("blocked_evacuation_route", result["risk_signals"])
        self.assertIn("electrical_risk", result["risk_signals"])

        self.assertEqual(result["risk_level"], "high")
        self.assertTrue(result["human_confirmation_required"])

        self.assertIn("get_sensor_status", result["tool_queries"])
        self.assertIn("get_route_status", result["tool_queries"])
        self.assertIn("get_resource_status", result["tool_queries"])
        self.assertIn("get_occupancy_status", result["tool_queries"])
        self.assertIn("get_equipment_status", result["tool_queries"])

    def test_restaurant_gas_fire(self) -> None:
        text = "烧烤店一楼燃气泄漏后发生爆炸并起火，现场有烟雾，2人受伤。"

        result = parse_incident(text)

        self.assertEqual(result["scenario_type"], "fire_emergency")
        self.assertEqual(result["building"]["type"], "restaurant")
        self.assertEqual(result["building"]["floor"], "1F")
        self.assertEqual(result["incident"]["fire_type"], "gas_fire_or_explosion")
        self.assertEqual(result["incident"]["smoke_level"], "medium")
        self.assertTrue(result["incident"]["people_status"]["injured_people"])
        self.assertEqual(result["incident"]["people_status"]["mentioned_people_count"], 2)

        self.assertIn("gas_risk", result["risk_signals"])
        self.assertIn("injured_people", result["risk_signals"])
        self.assertEqual(result["risk_level"], "high")
        self.assertTrue(result["human_confirmation_required"])
        self.assertIn("get_occupancy_status", result["tool_queries"])

    def test_chinese_people_count_is_extracted(self) -> None:
        text = "商场三楼电气间起火，现场浓烟较大，两名人员被困。"

        result = parse_incident(text)

        self.assertTrue(result["incident"]["people_status"]["possible_trapped_people"])
        self.assertEqual(
            result["incident"]["people_status"]["mentioned_people_count"],
            2,
        )
        self.assertIn("get_occupancy_status", result["tool_queries"])

    def test_negated_emergency_signals_low_risk(self) -> None:
        text = (
            "商场二楼进行日常消防巡查，暂未发现明火和烟雾，"
            "未发现人员被困，未发现通道堵塞。"
        )

        result = parse_incident(text)

        self.assertEqual(result["building"]["type"], "large_commercial_complex")
        self.assertEqual(result["building"]["floor"], "2F")

        self.assertEqual(result["scenario_type"], "unknown")
        self.assertFalse(result["incident"]["fire_detected"])
        self.assertIsNone(result["incident"]["fire_type"])
        self.assertIsNone(result["incident"]["smoke_level"])
        self.assertFalse(result["incident"]["people_status"]["possible_trapped_people"])
        self.assertFalse(result["incident"]["people_status"]["injured_people"])

        self.assertFalse(result["route_status"]["has_blocked_route"])
        self.assertEqual(result["route_status"]["blocked_routes"], [])

        self.assertEqual(result["risk_signals"], [])
        self.assertEqual(result["risk_level"], "low")
        self.assertEqual(result["tool_queries"], [])
        self.assertFalse(result["human_confirmation_required"])

if __name__ == "__main__":
    unittest.main()
