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


from scripts.evaluation.full_pipeline.eval_full_pipeline_ablation import (
    DEFAULT_CASES,
    DEFAULT_OUTPUT,
    METHOD_GROUPS,
    configure_llm_mode,
    evaluate,
    load_cases,
    restore_env,
)


class TestFullPipelineAblationEval(unittest.TestCase):
    def test_generated_result_contract(self):
        self.assertTrue(DEFAULT_OUTPUT.exists())
        payload = json.loads(DEFAULT_OUTPUT.read_text(encoding="utf-8"))
        expected_methods = METHOD_GROUPS["proposed"] + METHOD_GROUPS["module_ablations"]

        self.assertEqual("full_pipeline_ablation_evaluation_v1", payload.get("stage"))
        self.assertEqual("mock", payload.get("llm_mode"))
        self.assertEqual(300, payload.get("case_count"))
        self.assertEqual(METHOD_GROUPS, payload.get("method_groups"))
        self.assertEqual(expected_methods, [row["method"] for row in payload["result_summary_table"]])

        summaries = payload["method_summaries"]
        baseline = summaries["Full-Pipeline_LLM-enabled"]
        self.assertGreaterEqual(baseline["overall_accuracy"], 0.9)
        self.assertEqual(1.0, baseline["safe_router_reference_summary"]["scenario_tool_f1"])

        impacts = payload["impact_vs_baseline"]
        self.assertGreater(impacts["Full-Pipeline_ablation_no_safe_router"]["accuracy_drop_vs_baseline"], 0.3)
        self.assertGreater(impacts["Full-Pipeline_ablation_no_agent_brain"]["accuracy_drop_vs_baseline"], 0.3)
        self.assertGreater(impacts["Full-Pipeline_ablation_no_4B_evidence_grounding"]["accuracy_drop_vs_baseline"], 0.05)
        self.assertIn("failure_diagnostics", payload)
        self.assertIn("top_failed_components", payload["failure_diagnostics"]["Full-Pipeline_LLM-enabled"])

    def test_mock_llm_smoke_evaluation(self):
        old_env = configure_llm_mode("mock")
        try:
            payload = evaluate(load_cases(DEFAULT_CASES)[:3], llm_mode="mock")
        finally:
            restore_env(old_env)

        self.assertEqual(3, payload["case_count"])
        baseline = payload["method_summaries"]["Full-Pipeline_LLM-enabled"]
        self.assertEqual(1.0, baseline["overall_accuracy"])
        self.assertEqual(1.0, baseline["component_accuracy"]["stage_1_llm_enabled"])
        self.assertEqual(1.0, baseline["component_accuracy"]["agent_brain_llm"])
        self.assertGreater(
            payload["impact_vs_baseline"]["Full-Pipeline_ablation_no_stage_1_llm"]["accuracy_drop_vs_baseline"],
            0.0,
        )


if __name__ == "__main__":
    unittest.main()
