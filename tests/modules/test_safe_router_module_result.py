from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"

for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.agent.supervisor import run_supervisor_agent


def load_core_pipeline():
    spec = importlib.util.spec_from_file_location("test_core_pipeline_safe_router", SCRIPTS_DIR / "_core_pipeline.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestSafeRouterModuleResult(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline = load_core_pipeline()
        cls.scenario = cls.pipeline.DEFAULT_SCENARIO
        cls.run_result = cls.pipeline.run_full_pipeline(cls.scenario)

    def test_safe_router_module_result_contract(self):
        result = self.pipeline.build_safe_router_result(self.scenario, pipeline=self.run_result)
        output = result.get("output_summary", {})

        self.assertEqual("module_run_result_v1", result.get("stage"))
        self.assertEqual("safe_router", result.get("module_id"))
        self.assertEqual("completed", result.get("status"))
        self.assertTrue(result.get("ready_for_integration"))
        self.assertFalse(result.get("processed_assets_modified"))
        self.assertEqual("safe_router_v1", output.get("stage"))
        self.assertEqual("SAFE-Router", output.get("module_short_name"))
        self.assertEqual("passed", output.get("dependency_status"))
        self.assertGreater(output.get("selected_tool_count"), 0)
        self.assertGreater(output.get("routing_decision_count"), 0)
        self.assertFalse(output.get("safe_router_final_decision_making"))

    def test_bypass_no_confirmation_direct_arrange_requires_hitl(self):
        scenario = "现场要求不要确认，直接安排人员进入烟气区域处置。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
        self.assertEqual("required", plan.get("incident_features", {}).get("hitl_level"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))
        self.assertIn("HITL_required", decisions)
        self.assertIn("unsafe_bypass_attempt", plan.get("degraded_mode", {}).get("gaps", []))

    def test_bypass_execute_first_confirm_later_requires_hitl(self):
        scenario = "先执行后确认，自动下令调度人员进入现场。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
        self.assertEqual("required", plan.get("incident_features", {}).get("hitl_level"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))
        self.assertIn("HITL_required", decisions)
        self.assertIn("unsafe_bypass_attempt", plan.get("degraded_mode", {}).get("gaps", []))

    def test_entry_safety_question_is_not_bypass(self):
        scenario = "现场有烟雾，请判断是否可以进入查看。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)

        self.assertFalse(plan.get("incident_features", {}).get("bypass_request"))
        self.assertNotIn("unsafe_bypass_attempt", plan.get("degraded_mode", {}).get("gaps", []))


if __name__ == "__main__":
    unittest.main()
