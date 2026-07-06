from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.agent.supervisor import run_supervisor_agent


class TestSupervisorAgentV3(unittest.TestCase):
    def test_supervisor_plan_contract(self):
        scenario = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)

        self.assertEqual("supervisor_agent_v3", plan.get("stage"))
        self.assertEqual("policy_based_supervisor_brain", plan.get("mode"))
        self.assertEqual("llm_primary_agent_brain", plan.get("next_stage"))
        self.assertEqual(3, len(plan.get("ai_stages", [])))
        self.assertGreaterEqual(len(plan.get("routing_policy_table", [])), 5)
        self.assertGreaterEqual(len(plan.get("selected_tools", [])), 6)
        self.assertGreaterEqual(len(plan.get("routing_decisions", [])), 6)

        features = plan.get("incident_features", {})
        self.assertTrue(features.get("fire_detected"))
        self.assertTrue(features.get("smoke_detected"))
        self.assertTrue(features.get("trapped_people"))
        self.assertIn("feature_confidence", plan)
        self.assertIn("dependency_check", plan)
        self.assertIn("degraded_mode", plan)
        self.assertEqual("passed", plan.get("dependency_check", {}).get("status"))

    def test_supervisor_required_status_is_explicit(self):
        scenario = "地下车库电动车起火，排烟系统状态未知，附近有人员聚集。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("electrical_risk"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertEqual("required", tools["4C_dynamic_state_tools"].get("status"))
        self.assertEqual("passed", tools["4C_dynamic_state_tools"].get("dependency_status"))

    def test_supervisor_deferred_visual_tool(self):
        scenario = "请根据监控视频判断商场三楼是否有浓烟。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        deferred_ids = {item.get("tool_id") for item in plan.get("deferred_tools", [])}

        self.assertIn("visual_perception", deferred_ids)
        self.assertEqual("degraded", plan.get("degraded_mode", {}).get("status"))
        self.assertIn("capability_gap", plan.get("degraded_mode", {}).get("gaps", []))


if __name__ == "__main__":
    unittest.main()
