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

from scripts.evaluation.brain_router.eval_safe_router import DEFAULT_CASES, evaluate, load_cases


class TestSafeRouterBaselineAblationEval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = load_cases(DEFAULT_CASES)
        cls.expected_case_count = len(cls.cases)
        cls.payload = evaluate(cls.cases)
        cls.summaries = cls.payload["router_summaries"]

    def test_method_groups_are_present(self):
        self.assertEqual(["SAFE-Router"], self.payload["method_groups"]["proposed"])
        self.assertEqual(
            ["fixed_all_tools", "minimal_keyword_router", "legacy_query_router"],
            self.payload["method_groups"]["baselines"],
        )
        self.assertEqual(
            [
                "SAFE-Router_ablation_no_scenario_classification",
                "SAFE-Router_ablation_no_risk_tagging",
                "SAFE-Router_ablation_no_evidence_requirement_detection",
                "SAFE-Router_ablation_no_module_routing_policy",
            ],
            self.payload["method_groups"]["ablations"],
        )
        self.assertEqual(
            ["diagnostic_non_causal_projection_no_canonicalization"],
            self.payload["method_groups"]["diagnostics"],
        )
        self.assertEqual(
            "true_stage_reexecution",
            self.payload["causal_ablation_protocol"],
        )

    def test_all_methods_have_summaries(self):
        self.assertGreaterEqual(self.expected_case_count, 30)
        self.assertEqual(self.expected_case_count, self.payload["case_count"])
        for group in self.payload["method_groups"].values():
            for method_name in group:
                with self.subTest(method_name=method_name):
                    self.assertIn(method_name, self.summaries)
                    self.assertEqual(self.expected_case_count, self.summaries[method_name]["case_count"])

    def test_safe_router_beats_baselines_on_core_safety_metrics(self):
        safe = self.summaries["SAFE-Router"]

        fixed_all_tools = self.summaries["fixed_all_tools"]
        self.assertLessEqual(safe["unnecessary_hitl_rate"], fixed_all_tools["unnecessary_hitl_rate"])
        self.assertLessEqual(safe["scenario_over_routing_rate"], fixed_all_tools["scenario_over_routing_rate"])
        self.assertGreaterEqual(safe["explainability_score"], fixed_all_tools["explainability_score"])

        for baseline in ["minimal_keyword_router", "legacy_query_router"]:
            with self.subTest(baseline=baseline):
                other = self.summaries[baseline]
                self.assertLessEqual(safe["missing_hitl_rate"], other["missing_hitl_rate"])
                self.assertGreaterEqual(safe["capability_gap_pass_rate"], other["capability_gap_pass_rate"])
                self.assertGreaterEqual(safe["explainability_score"], other["explainability_score"])

    def test_modular_ablation_degrades_targeted_mechanisms(self):
        safe = self.summaries["SAFE-Router"]
        self.assertLess(
            self.summaries["diagnostic_non_causal_projection_no_canonicalization"]["feature_accuracy"],
            safe["feature_accuracy"],
        )
        self.assertGreater(
            self.summaries["SAFE-Router_ablation_no_risk_tagging"]["missing_hitl_rate"],
            safe["missing_hitl_rate"],
        )
        self.assertLess(
            self.summaries["SAFE-Router_ablation_no_evidence_requirement_detection"]["scenario_tool_recall"],
            safe["scenario_tool_recall"],
        )
        self.assertLess(
            self.summaries["SAFE-Router_ablation_no_module_routing_policy"]["dependency_pass_rate"],
            safe["dependency_pass_rate"],
        )


if __name__ == "__main__":
    unittest.main()
