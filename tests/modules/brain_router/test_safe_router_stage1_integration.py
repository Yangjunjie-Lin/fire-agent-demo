from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.behavior import QueryRouter
from fire_agent_demo.safe_router.semantic_adapter import run_semantic_adapter
from fire_agent_demo.safe_router import run_safe_router


def lightweight_behavior(scenario: str) -> dict:
    routing_decision = QueryRouter().decide(scenario).to_dict()
    return {
        "stage": "safe_router_stage1_integration_test_behavior",
        "raw_input": scenario,
        "structured_incident": {
            "query": scenario,
            "incident_type": "fire" if any(word in scenario for word in ["起火", "火灾", "明火", "燃烧", "冒火"]) else None,
        },
        "routing_decision": routing_decision,
        "routes": routing_decision.get("routes", []),
        "risk_level": routing_decision.get("risk_level"),
        "tool_queries": [],
        "rule_matches": [],
        "evidence_results": {"matches": [{"source_id": "stage1_test_stub"}]},
        "tool_results": {"stage1_test_stub": True},
        "requires_evidence": bool(routing_decision.get("requires_evidence")),
        "human_confirmation_required": bool(routing_decision.get("requires_human_confirmation")),
    }


class TestSafeRouterStage1Integration(unittest.TestCase):
    def test_stage1_metadata_reaches_supervisor_plan(self):
        scenario = "商场出口堵塞，有人员滞留，走廊有浓烟。"
        semantic = run_semantic_adapter(scenario, input_llm_mode="off")
        plan = run_safe_router(
            semantic["normalized_scenario"],
            lightweight_behavior(semantic["normalized_scenario"]),
            semantic_adapter_payload=semantic,
        )

        normalized = plan["normalized_incident"]
        hints = plan["evaluation_hints"]
        summary = plan["routing_summary"]

        self.assertEqual("safe_router_stage_1_semantic_adapter_v2", normalized["semantic_adapter_stage_1"]["stage"])
        self.assertIn("rule_signal_profile", normalized)
        self.assertIn("evidence_signal_profile", normalized)
        self.assertIn("rule_backed_groups", hints)
        self.assertIn("evidence_backed_groups", hints)
        self.assertIn("input_confidence", hints)
        self.assertIn("input_confidence_level", summary)
        self.assertIn("SAFE-Router Stage 1", plan["ai_stages"][0]["name"])

    def test_low_confidence_mock_is_gated_before_policy_kernel(self):
        scenario = "那边不太对，可能有人联系不上，顺便看看类似事故怎么处理。"
        semantic = run_semantic_adapter(scenario, input_llm_mode="mock")
        plan = run_safe_router(
            semantic["normalized_scenario"],
            lightweight_behavior(semantic["normalized_scenario"]),
            semantic_adapter_payload=semantic,
        )

        self.assertEqual("low", semantic["input_confidence"]["level"])
        self.assertEqual("mock", semantic["effective_input_llm_mode"])
        self.assertFalse(semantic["ai_api_called"])
        self.assertEqual("mock", plan["evaluation_hints"]["effective_input_llm_mode"])
        self.assertFalse(plan["routing_summary"]["real_world_execution_allowed"])


if __name__ == "__main__":
    unittest.main()
