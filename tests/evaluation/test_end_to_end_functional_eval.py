from __future__ import annotations

import json
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from scripts.evaluation.full_pipeline.eval_end_to_end_functional import (
    DEFAULT_CASES,
    DEFAULT_OUTPUT,
    configure_llm_mode,
    evaluate,
    load_cases,
    restore_env,
)


class TestEndToEndFunctionalEval(unittest.TestCase):
    def test_generated_result_contract(self):
        self.assertTrue(DEFAULT_OUTPUT.exists())
        payload = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))

        self.assertEqual("end_to_end_functional_evaluation_v1", payload.get("stage"))
        self.assertEqual("independent_pipeline_input_output_functional", payload.get("mode"))
        self.assertEqual("none", payload.get("reference_case_usage"))
        self.assertIn("end_to_end_functional_cases.jsonl", payload.get("case_source", ""))
        self.assertEqual(12, payload.get("case_count"))
        self.assertIn("end_to_end_summary", payload)
        self.assertIn("normal_input_output_accuracy", payload["end_to_end_summary"])
        self.assertIn("failure_diagnostics", payload)
        self.assertNotIn("module_functional_summary", payload)
        self.assertNotIn("module_checks", payload)

        output_accuracy = payload["end_to_end_summary"]["normal_input_output_accuracy"]
        self.assertGreater(output_accuracy, 0.5)
        self.assertLessEqual(output_accuracy, 1.0)

    def test_smoke_evaluation_does_not_use_reference_cases(self):
        old_env = configure_llm_mode("mock")
        try:
            payload = evaluate(load_cases(DEFAULT_CASES, max_cases=2), llm_mode="mock", show_cases=False)
        finally:
            restore_env(old_env)

        self.assertEqual(2, payload["case_count"])
        self.assertEqual("none", payload["reference_case_usage"])
        self.assertIn("end_to_end_summary", payload)
        self.assertNotIn("module_functional_summary", payload)
        self.assertEqual([], payload["case_results"])
        self.assertNotIn("safe_router_reference_cases", json.dumps(payload))


if __name__ == "__main__":
    unittest.main()
