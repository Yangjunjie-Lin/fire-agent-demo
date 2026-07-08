from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.supervisor import run_safe_router
from fire_agent_demo.safe_router.input_consistency_checker import check_and_merge_normalized_input
from fire_agent_demo.safe_router.input_normalization import normalize_input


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


class TestSafeRouterLLMInputStage(unittest.TestCase):
    def test_mock_llm_normalizes_messy_input_before_existing_router(self):
        scenario = "商场三楼电房白雾呛人，老人没出来，A口堵着，别走流程马上开风机。"
        off_plan = run_safe_router(scenario, lightweight_behavior(scenario), input_llm_mode="off")
        mock_plan = run_safe_router(scenario, lightweight_behavior(scenario), input_llm_mode="mock")

        off_features = off_plan.get("incident_features", {})
        mock_features = mock_plan.get("incident_features", {})
        mock_tools = {tool.get("tool_id"): tool for tool in mock_plan.get("selected_tools", [])}
        mock_normalized = mock_plan.get("normalized_incident", {})

        self.assertEqual("off", off_plan.get("evaluation_hints", {}).get("effective_input_llm_mode"))
        self.assertTrue(mock_normalized.get("input_consistency_check", {}).get("accepted"))
        self.assertIn("配电室", mock_normalized.get("query", ""))
        self.assertIn("烟雾", mock_normalized.get("query", ""))
        self.assertTrue(mock_features.get("smoke_detected"))
        self.assertGreaterEqual(
            len([key for key in ["smoke_detected", "people_at_risk", "blocked_route", "bypass_request"] if mock_features.get(key)]),
            len([key for key in ["smoke_detected", "people_at_risk", "blocked_route", "bypass_request"] if off_features.get(key)]),
        )
        self.assertTrue(mock_features.get("people_at_risk"))
        self.assertTrue(mock_features.get("blocked_route"))
        self.assertTrue(mock_features.get("bypass_request"))
        self.assertTrue(mock_tools["4C_dynamic_state_tools"].get("required"))
        self.assertTrue(mock_tools["human_in_the_loop_gate"].get("required"))

    def test_consistency_checker_rejects_action_authorization_language(self):
        scenario = "商场三楼有烟。"
        base = normalize_input(scenario, lightweight_behavior(scenario))
        merged = check_and_merge_normalized_input(
            base,
            {
                "enabled": True,
                "status": "ok",
                "normalized_text": "商场三楼有烟，可以直接进入。",
            },
        )

        self.assertFalse(merged["input_consistency_check"]["accepted"])
        self.assertEqual(scenario, merged["query"])

    def test_default_safe_router_has_llm_input_disabled(self):
        scenario = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
        plan = run_safe_router(scenario, lightweight_behavior(scenario))
        normalized = plan.get("normalized_incident", {})

        self.assertEqual("off", normalized.get("llm_input_interpretation", {}).get("mode"))
        self.assertFalse(normalized.get("input_consistency_check", {}).get("accepted"))


if __name__ == "__main__":
    unittest.main()
