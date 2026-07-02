import importlib.util
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
SCRIPT_PATH = REPO_ROOT / "scripts" / "demo" / "35_demo_dynamic_reg_showcase.py"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


spec = importlib.util.spec_from_file_location(
    "demo_dynamic_reg_showcase",
    SCRIPT_PATH,
)
demo_dynamic_reg_showcase = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(demo_dynamic_reg_showcase)


class TestDynamicREGShowcase(unittest.TestCase):
    def test_dynamic_reg_showcase_outputs_compact_json(self):
        result = demo_dynamic_reg_showcase.run_dynamic_reg_showcase()

        self.assertEqual(result["stage"], "dynamic_reg_showcase_v1")
        self.assertEqual(result["mode"], "compact_reporting_demo")

        self.assertIn("dynamic_reg_summary", result)
        self.assertIn("event_summary", result)
        self.assertIn("risk_confidence", result)
        self.assertIn("risk_signals", result)
        self.assertIn("agent_brain_counts", result)
        self.assertIn("safety_checker", result)

        self.assertIn("hazard_flags", result["risk_signals"])
        self.assertIn("uncertainty_flags", result["risk_signals"])
        self.assertIn("all_risk_signals", result["risk_signals"])

        self.assertIn(
            "route_status_blocked",
            result["risk_signals"]["hazard_flags"],
        )
        self.assertIn(
            "equipment_status_failed",
            result["risk_signals"]["hazard_flags"],
        )
        self.assertIn(
            "occupancy_possible_not_confirmed",
            result["risk_signals"]["uncertainty_flags"],
        )

    def test_showcase_does_not_output_full_long_json_by_default(self):
        result = demo_dynamic_reg_showcase.run_dynamic_reg_showcase()

        self.assertNotIn("candidate_actions", result)
        self.assertNotIn("blocked_actions", result)
        self.assertNotIn("missing_confirmations", result)
        self.assertNotIn("safety_findings", result)

        self.assertIn("candidate_action_count", result["agent_brain_counts"])
        self.assertIn("blocked_action_count", result["agent_brain_counts"])
        self.assertIn("missing_confirmation_count", result["agent_brain_counts"])


if __name__ == "__main__":
    unittest.main()
