from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.semantic_adapter import run_semantic_adapter


class TestSemanticAdapter(unittest.TestCase):
    def test_adapter_is_non_authoritative_by_default(self):
        payload = run_semantic_adapter("商场三楼电气间起火，浓烟较大，疑似有人被困。")

        self.assertEqual("ai_semantic_adapter_v1", payload["stage"])
        self.assertFalse(payload["enabled"])
        self.assertFalse(payload["ai_api_called"])
        self.assertFalse(payload["final_routing_authority"])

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


if __name__ == "__main__":
    unittest.main()
