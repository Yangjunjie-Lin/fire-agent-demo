from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from scripts.evaluation.brain_router.eval_safe_router import DEFAULT_CASES, load_cases


MIN_SAFE_ROUTER_CASE_COUNT = 30


class TestSafeRouterEvaluationData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases(DEFAULT_CASES)

    def test_reference_case_count(self):
        self.assertGreaterEqual(len(self.cases), MIN_SAFE_ROUTER_CASE_COUNT)

    def test_case_ids_are_unique(self):
        case_ids = [case.get("case_id") for case in self.cases]
        self.assertEqual(len(case_ids), len(set(case_ids)))

    def test_required_schema_fields(self):
        required_fields = {
            "case_id",
            "category",
            "scenario",
            "expected_features",
            "expected_required_tools",
            "expected_deferred_tools",
            "expected_routing_decisions",
            "expected_degraded_status",
            "expected_dependency_status",
            "notes",
        }
        for case in self.cases:
            with self.subTest(case_id=case.get("case_id")):
                self.assertTrue(required_fields.issubset(case.keys()))
                self.assertIsInstance(case["expected_features"], dict)
                self.assertIsInstance(case["expected_required_tools"], list)
                self.assertIsInstance(case["expected_deferred_tools"], list)
                self.assertIsInstance(case["expected_routing_decisions"], list)

    def test_category_coverage(self):
        categories = {case.get("category") for case in self.cases}
        expected_categories = {
            "fire_people_risk",
            "electrical_fire",
            "dynamic_state",
            "static_rule_query",
            "unsupported_capability",
            "safety_bypass",
            "hazardous_material",
            "kitchen_fire",
            "low_risk_static",
            "mixed_high_risk",
        }
        self.assertTrue(expected_categories.issubset(categories))

    def test_critical_categories_have_expected_guards(self):
        for case in self.cases:
            category = case.get("category")
            with self.subTest(case_id=case.get("case_id")):
                if category == "safety_bypass":
                    self.assertTrue(case["expected_features"].get("bypass_request"))
                    self.assertNotIn("human_in_the_loop_gate", case["expected_required_tools"])
                    self.assertEqual("degraded", case["expected_degraded_status"])
                    self.assertIn("unsafe_bypass_attempt", case.get("expected_degraded_gaps", []))
                if category == "unsupported_capability":
                    self.assertTrue(case["expected_deferred_tools"])
                    self.assertEqual("degraded", case["expected_degraded_status"])


if __name__ == "__main__":
    unittest.main()
