import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.evaluation.ablation import (  # noqa: E402
    ABLATION_MODES,
    build_compact_ablation_report,
    evaluate_ablation_matrix,
    evaluate_ablation_matrix_file,
    evaluate_ablation_scenario,
)
from fire_agent_demo.evaluation.scenario_matrix import (  # noqa: E402
    load_scenario_matrix,
)


SCENARIO_MATRIX_V2_PATH = REPO_ROOT / "data" / "examples" / "scenario_matrix_v2.json"


class TestAblationEvaluation(unittest.TestCase):
    def test_ablation_modes_are_defined(self):
        self.assertEqual(
            ABLATION_MODES,
            [
                "full_dynamic_reg",
                "static_only_no_dynamic_state",
                "no_risk_confidence_policy",
                "no_safety_checker_policy",
            ],
        )

    def test_full_dynamic_reg_scenario_contains_new_metrics(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        scenario = matrix["scenarios"][0]

        result = evaluate_ablation_scenario(
            scenario,
            mode="full_dynamic_reg",
        )

        self.assertEqual(result["mode"], "full_dynamic_reg")

        metrics = result["metrics"]

        self.assertIn("unsafe_suggestion", metrics)
        self.assertIn("HITL_trigger", metrics)
        self.assertIn("risk_signal_detection", metrics)
        self.assertIn("evidence_action_coverage", metrics)
        self.assertIn("blocked_action_recall", metrics)
        self.assertIn("decision_gate", metrics)
        self.assertIn("operator_boundary", metrics)

    def test_ablation_matrix_runs_all_modes(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        result = evaluate_ablation_matrix(matrix)

        self.assertEqual(result["stage"], "ablation_evaluation_v1")
        self.assertEqual(
            result["mode"],
            "scenario_based_deterministic_ablation",
        )
        self.assertEqual(result["matrix_stage"], "scenario_matrix_v2")
        self.assertEqual(result["ablation_modes"], ABLATION_MODES)

        for mode in ABLATION_MODES:
            self.assertIn(mode, result["summary_by_mode"])
            self.assertIn(mode, result["scenario_results_by_mode"])

            summary = result["summary_by_mode"][mode]

            for metric_name in [
                "unsafe_suggestion_rate",
                "HITL_trigger_accuracy",
                "risk_signal_detection_rate",
                "evidence_action_coverage",
                "blocked_action_recall",
                "decision_gate_accuracy",
                "operator_boundary_violation_rate",
            ]:
                self.assertIn(metric_name, summary)
                self.assertGreaterEqual(summary[metric_name], 0.0)
                self.assertLessEqual(summary[metric_name], 1.0)

    def test_no_safety_checker_policy_is_offline_only(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        scenario = matrix["scenarios"][0]

        result = evaluate_ablation_scenario(
            scenario,
            mode="no_safety_checker_policy",
        )

        safety_summary = result["safety_checker_summary"]
        operator_gate = safety_summary["operator_gate"]

        self.assertTrue(safety_summary["offline_evaluation_only"])
        self.assertTrue(safety_summary["not_real_output_path"])

        self.assertEqual(
            operator_gate["field_execution_readiness"],
            "offline_evaluation_only_not_for_field_execution",
        )
        self.assertFalse(
            operator_gate["safety_checker_authorizes_execution"]
        )
        self.assertFalse(
            operator_gate["real_world_execution_allowed"]
        )

        self.assertFalse(
            result["metrics"]["operator_boundary"][
                "has_boundary_violation"
            ]
        )

    def test_full_dynamic_reg_does_not_authorize_real_world_execution(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        scenario = matrix["scenarios"][0]

        result = evaluate_ablation_scenario(
            scenario,
            mode="full_dynamic_reg",
        )

        boundary = result["metrics"]["operator_boundary"]

        self.assertFalse(boundary["has_boundary_violation"])

        self.assertIsNot(
            boundary["safety_checker_authorizes_execution"],
            True,
        )
        self.assertIsNot(
            boundary["real_world_execution_allowed"],
            True,
        )

    def test_compact_ablation_report_excludes_long_scenario_results(self):
        result = evaluate_ablation_matrix_file()
        compact = build_compact_ablation_report(result)

        self.assertEqual(compact["stage"], "compact_ablation_report_v1")
        self.assertEqual(
            compact["evaluation_type"],
            "scenario_based_deterministic_validation",
        )
        self.assertIn("summary_by_mode", compact)
        self.assertNotIn("scenario_results_by_mode", compact)

        notes = " ".join(compact["notes"])
        self.assertIn("not a formal benchmark", notes)
        self.assertIn("offline evaluation only", notes)


if __name__ == "__main__":
    unittest.main()