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


class TestSupervisorAgentV1(unittest.TestCase):
    def test_supervisor_plan_contract(self):
        scenario = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)

        self.assertEqual("supervisor_agent_v1", plan.get("stage"))
        self.assertEqual("tool_routing_and_flow_planning", plan.get("orchestration_role"))
        self.assertEqual("llm_primary_agent_brain", plan.get("next_stage"))
        self.assertEqual(3, len(plan.get("ai_stages", [])))
        self.assertGreaterEqual(len(plan.get("selected_tools", [])), 6)

        tool_ids = {tool.get("tool_id") for tool in plan.get("selected_tools", [])}
        self.assertIn("input_parser", tool_ids)
        self.assertIn("4A_rule_filter", tool_ids)
        self.assertIn("4B_evidence_grounding", tool_ids)
        self.assertIn("4C_dynamic_state_tools", tool_ids)
        self.assertIn("llm_primary_agent_brain", tool_ids)
        self.assertIn("response_composer", tool_ids)

    def test_supervisor_keeps_skipped_tools_explicit(self):
        scenario = "查询大型商业综合体消防安全管理规则的依据。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        skipped_ids = {item.get("tool_id") for item in plan.get("skipped_tools", [])}

        self.assertIn("visual_perception", skipped_ids)
        self.assertIn("field_actuation", skipped_ids)


if __name__ == "__main__":
    unittest.main()
