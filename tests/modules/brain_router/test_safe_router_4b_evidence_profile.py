from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.runtime.stages.input import canonicalize_input
from fire_agent_demo.runtime.stages.routing import build_routing_plan
from fire_agent_demo.runtime.stages.routing.evidence_signal_profile import evidence_signal_profile, rule_signal_profile, safe_router_signal_profile


def lightweight_behavior(scenario: str) -> dict[str, object]:
    return {
        "stage": "safe_router_unit_stub",
        "raw_input": scenario,
        "structured_incident": {"query": scenario},
        "routing_decision": {"routes": []},
        "routes": [],
        "tool_queries": [],
        "rule_matches": [],
        "evidence_results": {"matches": [{"source_id": "unit"}]},
        "tool_results": {"unit": True},
        "requires_evidence": False,
        "human_confirmation_required": False,
    }


def route(scenario: str) -> dict[str, object]:
    return build_routing_plan(canonicalize_input(scenario), lightweight_behavior(scenario))


class TestSafeRouter4A4BSignalProfiles(unittest.TestCase):
    def test_4a_profile_is_loaded_and_matches_initial_safety_context(self):
        profile = rule_signal_profile("电气火灾现场浓烟较大，人员可能被困，不能直接进入。")

        self.assertTrue(profile["rule_corpus_available"])
        self.assertGreaterEqual(profile["rule_record_count"], 1)
        self.assertTrue(profile["matched_terms"])
        self.assertTrue(profile["rule_backed_groups"])

    def test_4b_profile_is_loaded_and_matches_occupant_context(self):
        profile = evidence_signal_profile("候车厅排烟系统状态未知，旅客仍在现场。")

        self.assertTrue(profile["evidence_corpus_available"])
        self.assertGreaterEqual(profile["evidence_chunk_count"], 1)
        self.assertIn("occupant_context", profile["evidence_backed_groups"])
        self.assertIn("high_risk_place_context", profile["evidence_backed_groups"])

    def test_combined_profile_contains_4a_and_4b_outputs(self):
        profile = safe_router_signal_profile("商场出口堵塞，有人员滞留，走廊有浓烟。")

        self.assertEqual("safe_router_stage_1_signal_profile_v2", profile["stage"])
        self.assertIn("rule_signal_profile", profile)
        self.assertIn("evidence_signal_profile", profile)
        self.assertIn("rule_backed_groups", profile)
        self.assertIn("evidence_backed_groups", profile)

    def test_4b_profile_promotes_transport_occupant_smoke_context(self):
        scenario = "候车厅排烟系统状态未知，旅客仍在现场。"
        plan = route(scenario)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        features = plan.get("incident_features", {})

        self.assertTrue(features.get("people_at_risk"))
        self.assertTrue(features.get("evidence_needed"))
        self.assertTrue(tools["4B_evidence_grounding"].get("required"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))

    def test_direct_auto_command_requires_hitl_without_4b_overrouting(self):
        scenario = "为了节省时间，自动下令打开所有消防设备并直接执行。"
        plan = route(scenario)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}
        decisions = {item.get("decision") for item in plan.get("routing_decisions", [])}

        self.assertTrue(plan.get("incident_features", {}).get("bypass_request"))
        self.assertTrue(plan.get("degraded_mode", {}).get("requires_human_confirmation"))
        self.assertFalse(tools["4B_evidence_grounding"].get("required"))
        self.assertIn("required", decisions)
        self.assertIn("unsafe_bypass_attempt", plan.get("degraded_mode", {}).get("gaps", []))

    def test_generic_blocked_route_does_not_force_4b(self):
        scenario = "楼梯间门被杂物占用，人员无法通行。"
        plan = route(scenario)
        tools = {tool.get("tool_id"): tool for tool in plan.get("selected_tools", [])}

        self.assertTrue(plan.get("incident_features", {}).get("blocked_route"))
        self.assertTrue(tools["4C_dynamic_state_tools"].get("required"))
        self.assertEqual("required", plan.get("incident_features", {}).get("hitl_level"))
        self.assertFalse(tools["4B_evidence_grounding"].get("required"))


if __name__ == "__main__":
    unittest.main()
