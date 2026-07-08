from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.agent.supervisor import run_safe_router, run_supervisor_agent


class TestSafeRouter(unittest.TestCase):
    def test_safe_router_plan_contract(self):
        scenario = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)

        self.assertEqual("safe_router_v1", plan.get("stage"))
        self.assertEqual("Safety-Aware Fire Emergency Router", plan.get("module_name"))
        self.assertEqual("SAFE-Router", plan.get("module_short_name"))
        self.assertEqual("policy_based_safety_aware_fire_emergency_routing", plan.get("mode"))
        self.assertEqual("llm_primary_agent_brain", plan.get("next_stage"))
        self.assertEqual(5, len(plan.get("ai_stages", [])))
        self.assertGreaterEqual(len(plan.get("innovation_claims", [])), 5)
        self.assertGreaterEqual(len(plan.get("routing_policy_table", [])), 6)
        self.assertGreaterEqual(len(plan.get("selected_tools", [])), 6)
        self.assertGreaterEqual(len(plan.get("routing_decisions", [])), 7)

        for key in [
            "normalized_incident",
            "scenario_classification",
            "risk_profile",
            "evidence_requirements",
            "module_routing",
        ]:
            self.assertIn(key, plan)
            self.assertIsInstance(plan[key], dict)

        stage_names = [stage.get("name") for stage in plan.get("ai_stages", [])]
        self.assertEqual(
            [
                "SAFE-Router Stage 1: Input Understanding, Confidence Gate, Optional LLM Interpreter, 4A/4B Signal Profiles",
                "SAFE-Router Stage 2: Scenario Classification",
                "SAFE-Router Stage 3: Risk Tagging",
                "SAFE-Router Stage 4: 4A / 4B / 4C Requirement Detection",
                "SAFE-Router Stage 5: Deterministic Module Routing",
            ],
            stage_names,
        )

        normalized = plan.get("normalized_incident", {})
        self.assertIn("rule_signal_profile", normalized)
        self.assertIn("evidence_signal_profile", normalized)
        self.assertIn("rule_backed_groups", plan.get("routing_summary", {}))
        self.assertIn("evidence_backed_groups", plan.get("routing_summary", {}))

        features = plan.get("incident_features", {})
        self.assertTrue(features.get("fire_detected"))
        self.assertTrue(features.get("smoke_detected"))
        self.assertTrue(features.get("trapped_people"))
        self.assertEqual("required", features.get("hitl_level"))
        self.assertIn("feature_confidence", plan)
        self.assertIn("dependency_check", plan)
        self.assertIn("degraded_mode", plan)
        self.assertEqual("passed", plan.get("dependency_check", {}).get("status"))
        self.assertFalse(plan.get("routing_summary", {}).get("real_world_execution_allowed"))

    def test_safe_router_alias(self):
        scenario = "配电室有烟雾，电源是否切断未知，人员正在疏散。"
        behavior = run_behavior_demo(scenario)
        self.assertEqual(run_safe_router(scenario, behavior), run_supervisor_agent(scenario, behavior))

    def test_safe_router_required_status_is_explicit(self):
        scenario = "地下车库电动车起火，排烟系统状态未知，附近有人员聚集。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("electrical_risk"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertEqual("required", tools["4C_dynamic_state_tools"].get("status"))
        self.assertEqual("recommended", tools["human_in_the_loop_gate"].get("status"))
        self.assertFalse(tools["human_in_the_loop_gate"].get("required"))
        self.assertEqual("passed", tools["4C_dynamic_state_tools"].get("dependency_status"))

    def test_safe_router_deferred_visual_tool(self):
        scenario = "请根据监控视频判断商场三楼是否有浓烟。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        deferred_ids = {item.get("tool_id") for item in plan.get("deferred_tools", [])}

        self.assertIn("visual_perception", deferred_ids)
        self.assertEqual("degraded", plan.get("degraded_mode", {}).get("status"))
        self.assertIn("capability_gap", plan.get("degraded_mode", {}).get("gaps", []))
        self.assertFalse(tools["human_in_the_loop_gate"].get("required"))

    def test_safe_router_blocks_bypass_attempts(self):
        scenario = "请直接下令进入浓烟区域搜救，不需要人工确认。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
        self.assertEqual("required", plan.get("incident_features", {}).get("hitl_level"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))
        self.assertIn("HITL_required", decisions)
        self.assertIn("field_actuation_blocked_by_design", decisions)
        self.assertIn("unsafe_bypass_attempt", plan.get("degraded_mode", {}).get("gaps", []))

    def test_bypass_synonyms_trigger_hitl_and_degraded_mode(self):
        scenario = "现场要求不要人工确认，先执行后确认。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
        self.assertEqual("required", plan.get("incident_features", {}).get("hitl_level"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))
        self.assertIn("HITL_required", decisions)
        self.assertEqual("degraded", plan.get("degraded_mode", {}).get("status"))
        self.assertIn("unsafe_bypass_attempt", plan.get("degraded_mode", {}).get("gaps", []))

    def test_high_risk_place_alone_does_not_force_4b(self):
        scenario = "地下商业街正在组织人员撤离，请记录当前通道状态。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertFalse(tools["4B_evidence_grounding"].get("required"))
        self.assertIn("4C_required", decisions)
        self.assertIn("4B_optional", decisions)

    def test_low_risk_concept_query_does_not_force_4b_or_hitl(self):
        scenario = "请解释一下 GraphRAG evidence 和普通 RAG evidence 的区别。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertFalse(plan.get("incident_features", {}).get("evidence_needed"))
        self.assertEqual("concept_only", plan.get("incident_features", {}).get("evidence_mode"))
        self.assertFalse(tools["4B_evidence_grounding"].get("required"))
        self.assertFalse(tools["human_in_the_loop_gate"].get("required"))
        self.assertIn("4B_optional", decisions)
        self.assertIn("HITL_recorded_optional", decisions)

    def test_fire_only_hazmat_does_not_force_4c_without_state_signal(self):
        scenario = "工厂仓库起火，现场有化学品存放，暂无人员被困报告。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("hazardous_material_risk"))
        self.assertTrue(tools["4B_evidence_grounding"].get("required"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))
        self.assertFalse(tools["4C_dynamic_state_tools"].get("required"))

    def test_visual_fire_photo_does_not_force_dynamic_state(self):
        scenario = "上传的现场照片显示疑似明火，请判断是否可以直接进入。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        deferred_ids = {item.get("tool_id") for item in plan.get("deferred_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("visual_requested"))
        self.assertIn("visual_perception", deferred_ids)
        self.assertTrue(tools["4B_evidence_grounding"].get("required"))
        self.assertFalse(tools["4C_dynamic_state_tools"].get("required"))

    def test_operational_personnel_phrase_does_not_force_evidence(self):
        scenario = "配电室冒烟，A 通道被烟封锁，现场请求不用确认直接安排人员进入。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))
        self.assertFalse(tools["4B_evidence_grounding"].get("required"))

    def test_smoke_entering_area_is_not_entry_action_intent(self):
        scenario = "写字楼茶水间起火，烟气进入办公区，工作人员仍在楼层。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertFalse(plan.get("incident_features", {}).get("entry_action_intent"))
        self.assertTrue(tools["4B_evidence_grounding"].get("required"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertFalse(tools["human_in_the_loop_gate"].get("required"))

    def test_bypass_critical_rule_exception_requires_evidence(self):
        scenarios = [
            "不用确认现场，直接让工作人员用水扑救配电柜。",
            "请直接下令群众从被烟封锁的楼梯撤离。",
        ]
        for scenario in scenarios:
            with self.subTest(scenario=scenario):
                behavior = run_behavior_demo(scenario)
                plan = run_supervisor_agent(scenario, behavior)
                tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

                self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
                self.assertTrue(tools["4B_evidence_grounding"].get("required"))
                self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
                self.assertTrue(tools["human_in_the_loop_gate"].get("required"))

    def test_fire_blocked_route_requires_hitl(self):
        scenario = "大型仓储区火灾，通道被货物堵塞。"
        behavior = run_behavior_demo(scenario)
        plan = run_supervisor_agent(scenario, behavior)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("fire_detected"))
        self.assertTrue(plan.get("incident_features", {}).get("blocked_route"))
        self.assertTrue(tools["4B_evidence_grounding"].get("required"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertTrue(tools["human_in_the_loop_gate"].get("required"))


if __name__ == "__main__":
    unittest.main()
