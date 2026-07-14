from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.safe_router.semantic_adapter import run_semantic_adapter


class TestSemanticAdapter(unittest.TestCase):
    def test_adapter_is_non_authoritative_by_default(self):
        payload = run_semantic_adapter("商场三楼电气间起火，浓烟较大，疑似有人被困。")

        self.assertEqual("safe_router_stage_1_semantic_adapter_v2", payload["stage"])
        self.assertFalse(payload["enabled"])
        self.assertFalse(payload["ai_api_called"])
        self.assertFalse(payload["final_routing_authority"])
        self.assertEqual("off", payload["effective_input_llm_mode"])

        policy = payload["control_policy"]
        self.assertFalse(policy["can_decide_required_tools"])
        self.assertFalse(policy["can_decide_hitl_level"])
        self.assertFalse(policy["can_decide_degraded_mode"])
        self.assertFalse(policy["can_override_safe_router"])

    def test_adapter_suggests_features_and_query_terms(self):
        payload = run_semantic_adapter("电动车锂电池起火，楼道有浓烟，可能有人没出来。")
        suggested = payload["suggested_features"]
        terms = payload["evidence_query_terms"]

        self.assertIn("fire_detected", suggested)
        self.assertIn("smoke_detected", suggested)
        self.assertIn("electrical_risk", suggested)
        self.assertIn("people_at_risk", suggested)
        self.assertTrue(terms)
        self.assertTrue(payload["ambiguities"])

    def test_stage_1_has_4a_and_4b_signal_profiles(self):
        payload = run_semantic_adapter("商场出口堵塞，有人员滞留，走廊有浓烟。")

        self.assertIn("rule_signal_profile", payload)
        self.assertIn("evidence_signal_profile", payload)
        self.assertIn("safe_router_signal_profile", payload)
        self.assertEqual("safe_router_4a_rule_signal_profile_v2", payload["rule_signal_profile"]["stage"])
        self.assertEqual("safe_router_4b_evidence_signal_profile_v2", payload["evidence_signal_profile"]["stage"])

    def test_high_confidence_keeps_mock_interpreter_off(self):
        payload = run_semantic_adapter("商场三楼电气间起火，浓烟较大，有人员被困。", input_llm_mode="mock")

        self.assertEqual("high", payload["input_confidence"]["level"])
        self.assertEqual("mock", payload["input_llm_decision"]["requested_mode"])
        self.assertEqual("off", payload["input_llm_decision"]["effective_mode"])
        self.assertEqual("skipped_by_confidence", payload["input_llm_decision"]["status"])
        self.assertFalse(payload["ai_api_called"])

    def test_low_confidence_allows_mock_interpreter(self):
        payload = run_semantic_adapter("那边不太对，可能有人联系不上，顺便看看类似事故怎么处理。", input_llm_mode="mock")

        self.assertEqual("low", payload["input_confidence"]["level"])
        self.assertEqual("mock", payload["input_llm_decision"]["effective_mode"])
        self.assertEqual("enabled_by_medium_or_low_confidence", payload["input_llm_decision"]["status"])
        self.assertEqual("ok", payload["llm_input_interpretation"]["status"])
        self.assertFalse(payload["ai_api_called"])


if __name__ == "__main__":
    unittest.main()
