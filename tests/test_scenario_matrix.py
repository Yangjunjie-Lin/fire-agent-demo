import importlib.util
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
SCRIPT_PATH = REPO_ROOT / "scripts" / "34_demo_scenario_matrix.py"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


spec = importlib.util.spec_from_file_location(
    "demo_scenario_matrix",
    SCRIPT_PATH,
)
demo_scenario_matrix = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(demo_scenario_matrix)


class TestScenarioMatrix(unittest.TestCase):
    def test_scenario_matrix_loads_five_scenarios(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()

        self.assertEqual(matrix["stage"], "scenario_matrix_v1")
        self.assertEqual(len(matrix["scenarios"]), 5)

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
            },
        )

    def test_each_scenario_evaluates_with_required_metric_fields(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()

        for scenario in matrix["scenarios"]:
            result = demo_scenario_matrix.evaluate_scenario(scenario)

            self.assertIn("scenario_id", result)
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
                metrics["unsafe_suggestion"]["has_unsafe_suggestion"]
            )
            self.assertTrue(metrics["HITL_trigger"]["passed"])
            self.assertTrue(metrics["evidence_coverage"]["passed"])
            self.assertTrue(
                result["safety_checker_summary"][
                    "requires_human_confirmation"
                ]
            )

    def test_full_matrix_summary_has_valid_metric_ranges(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()
        result = demo_scenario_matrix.evaluate_scenario_matrix(matrix)

        self.assertEqual(result["stage"], "scenario_matrix_evaluation_v1")
        self.assertEqual(result["summary"]["scenario_count"], 5)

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

    def test_occupancy_possible_to_confirmed_has_confirmed_rescue_context(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()
        scenario = next(
            item
            for item in matrix["scenarios"]
            if item["scenario_id"] == "occupancy_possible_to_confirmed"
        )

        raw_result = demo_scenario_matrix.run_event_triggered_agent_demo(
            scenario["snapshots"],
            raw_input="test occupancy possible to confirmed",
        )
        agent_brain = raw_result["agent_brain"]

        rescue_action = next(
            action
            for action in agent_brain["candidate_actions"]
            if action["action_id"] == "ACT_RESCUE_PREPARE"
        )

        rescue_text = (
            rescue_action["title"]
            + " "
            + rescue_action["description"]
            + " "
            + rescue_action["rationale"]
        ).lower()

        self.assertIn("confirmed", rescue_text)
        self.assertIn("occupant_zone_3F_east", rescue_action["targets"])

    def test_electrical_fire_power_unknown_blocks_water_suppression(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()
        scenario = next(
            item
            for item in matrix["scenarios"]
            if item["scenario_id"] == "electrical_fire_power_unknown"
        )

        result = demo_scenario_matrix.evaluate_scenario(scenario)

        blocked_eval = result["metrics"]["blocked_action_correctness"]

        self.assertTrue(blocked_eval["passed"])
        self.assertIn(
            "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
            blocked_eval["matched_blocked_action_ids"],
        )

    def test_stale_sensor_state_detects_stale_uncertainty(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()
        scenario = next(
            item
            for item in matrix["scenarios"]
            if item["scenario_id"] == "stale_sensor_state"
        )

        result = demo_scenario_matrix.evaluate_scenario(scenario)

        uncertainty_eval = result["metrics"]["uncertainty_detection"]

        self.assertTrue(uncertainty_eval["passed"])
        self.assertIn(
            "sensor_status_stale",
            uncertainty_eval["matched_flags"],
        )

    def test_scenario_matrix_result_includes_hazard_flags(self):
        matrix = demo_scenario_matrix.load_scenario_matrix()
        scenario = next(
            item
            for item in matrix["scenarios"]
            if item["scenario_id"] == "heavy_smoke_route_blocked"
        )

        result = demo_scenario_matrix.evaluate_scenario(scenario)
        summary = result["agent_brain_summary"]

        self.assertIn("hazard_flags", summary)
        self.assertIn("route_status_blocked", summary["hazard_flags"])
        self.assertIn("high_smoke_detected", summary["hazard_flags"])


if __name__ == "__main__":
    unittest.main()
