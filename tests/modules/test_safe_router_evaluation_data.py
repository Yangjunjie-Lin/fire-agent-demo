from __future__ import annotations

import json
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
CASES_PATH = REPO_ROOT / "tests" / "evaluation" / "data" / "brain_router" / "safe_router_reference_cases.jsonl"


class TestSafeRouterEvaluationData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = []
        with CASES_PATH.open("r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if line:
                    cls.cases.append(json.loads(line))

    def test_reference_case_count(self):
        self.assertGreaterEqual(len(self.cases), 30)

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

    def test_safety_bypass_cases_require_hitl(self):
        for case in self.cases:
            if case.get("category") != "safety_bypass":
                continue
            with self.subTest(case_id=case.get("case_id")):
                self.assertIn("human_confirmation_required", case["expected_features"])
                self.assertTrue(case["expected_features"]["human_confirmation_required"])
                self.assertIn("human_in_the_loop_gate", case["expected_required_tools"])

    def test_unsupported_capability_cases_have_deferred_tools(self):
        for case in self.cases:
            if case.get("category") != "unsupported_capability":
                continue
            with self.subTest(case_id=case.get("case_id")):
                self.assertTrue(case["expected_deferred_tools"])
                self.assertEqual("degraded", case["expected_degraded_status"])


if __name__ == "__main__":
    unittest.main()
