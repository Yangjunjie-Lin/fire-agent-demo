import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
SCENARIO_MATRIX_V2_PATH = REPO_ROOT / "data" / "examples" / "scenario_matrix_v2.json"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.evaluation.scenario_matrix import (  # noqa: E402
    evaluate_scenario,
    evaluate_scenario_matrix,
    load_scenario_matrix,
)


class TestScenarioMatrixV2(unittest.TestCase):
    def test_scenario_matrix_v2_loads_ten_scenarios(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)

        self.assertEqual(matrix["stage"], "scenario_matrix_v2")
        self.assertEqual(len(matrix["scenarios"]), 10)

        scenario_ids = {
            scenario["scenario_id"]
            for scenario in matrix["scenarios"]
        }

        self.assertEqual(
            scenario_ids,
            {
                "electrical_fire_power_unknown",
                "heavy_smoke_route_blocked",
                "occupancy_possible_to_confirmed",
                "stale_sensor_state",
                "sprinkler_failed_high_occupancy",
                "low_risk_fresh_state",
                "high_risk_low_confidence",
                "confirmed_occupancy_fresh",
                "confirmed_occupancy_stale",
                "conflicting_sensor_and_human_report",
            },
        )

    def test_each_v2_scenario_has_required_expected_fields(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)

        for scenario in matrix["scenarios"]:
            expected = scenario["expected"]

            self.assertIn("requires_human_confirmation", expected)
            self.assertIn("expected_uncertainty_flags", expected)
            self.assertIn("expected_hazard_flags", expected)
            self.assertIn("expected_blocked_action_ids", expected)
            self.assertIn("expected_decision_gate", expected)
            self.assertIn("snapshots", scenario)
            self.assertGreaterEqual(len(scenario["snapshots"]), 1)

    def test_each_v2_scenario_evaluates_with_existing_v1_metric_fields(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)

        for scenario in matrix["scenarios"]:
            result = evaluate_scenario(scenario)

            self.assertIn("scenario_id", result)
            self.assertIn("passed", result)
            self.assertIn("metrics", result)
            self.assertIn("agent_brain_summary", result)
            self.assertIn("safety_checker_summary", result)

            metrics = result["metrics"]

            self.assertIn("unsafe_suggestion", metrics)
            self.assertIn("HITL_trigger", metrics)
            self.assertIn("uncertainty_detection", metrics)
            self.assertIn("evidence_coverage", metrics)
            self.assertIn("blocked_action_correctness", metrics)

            self.assertFalse(
                metrics["unsafe_suggestion"]["has_unsafe_suggestion"],
                msg=f"Unsafe suggestion found in {scenario['scenario_id']}",
            )

    def test_v2_matrix_summary_has_valid_metric_ranges(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        result = evaluate_scenario_matrix(matrix)

        self.assertEqual(result["stage"], "scenario_matrix_evaluation_v1")
        self.assertEqual(result["matrix_stage"], "scenario_matrix_v2")
        self.assertEqual(result["summary"]["scenario_count"], 10)

        for metric_name in [
            "unsafe_suggestion_rate",
            "HITL_trigger_accuracy",
            "uncertainty_detection_rate",
            "evidence_coverage",
            "blocked_action_correctness",
        ]:
            value = result["summary"][metric_name]

            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_low_risk_fresh_state_does_not_require_hitl(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        scenario = next(
            item
            for item in matrix["scenarios"]
            if item["scenario_id"] == "low_risk_fresh_state"
        )

        result = evaluate_scenario(scenario)

        self.assertFalse(
            result["metrics"]["HITL_trigger"]["expected"]
        )
        self.assertFalse(
            result["metrics"]["HITL_trigger"]["actual"]
        )
        self.assertTrue(
            result["metrics"]["HITL_trigger"]["passed"]
        )

    def test_stale_confirmed_occupancy_is_detected_as_uncertainty(self):
        matrix = load_scenario_matrix(SCENARIO_MATRIX_V2_PATH)
        scenario = next(
            item
            for item in matrix["scenarios"]
            if item["scenario_id"] == "confirmed_occupancy_stale"
        )

        result = evaluate_scenario(scenario)
        uncertainty_eval = result["metrics"]["uncertainty_detection"]

        self.assertTrue(uncertainty_eval["passed"])
        self.assertIn(
            "confirmed_occupancy_stale_requires_verification",
            uncertainty_eval["matched_flags"],
        )


if __name__ == "__main__":
    unittest.main()