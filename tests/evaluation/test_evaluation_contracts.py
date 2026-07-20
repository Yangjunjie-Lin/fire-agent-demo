from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


class TestEvaluationContracts(unittest.TestCase):
    def test_scenario_matrix_result_shape(self):
        from fire_agent_demo.control_planes.evaluation.scenario_matrix import evaluate_scenario_matrix_file

        result = evaluate_scenario_matrix_file()
        self.assertIn("stage", result)
        self.assertIn("summary", result)

    def test_ablation_result_shape(self):
        from fire_agent_demo.control_planes.evaluation.ablation import evaluate_ablation_matrix_file

        result = evaluate_ablation_matrix_file()
        self.assertIn("stage", result)
        self.assertIn("summary_by_mode", result)


if __name__ == "__main__":
    unittest.main()
