import json
import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.evaluation.ablation import (  # noqa: E402
    ABLATION_MODES,
    evaluate_ablation_matrix_file,
)
from fire_agent_demo.evaluation.report import (  # noqa: E402
    build_compact_evaluation_summary,
    build_markdown_evaluation_report,
    generate_evaluation_report_files,
    write_evaluation_report_files,
)


class TestCompactEvaluationReport(unittest.TestCase):
    def test_compact_summary_has_required_fields(self):
        ablation_result = evaluate_ablation_matrix_file()
        summary = build_compact_evaluation_summary(ablation_result)

        self.assertEqual(summary["stage"], "evaluation_summary_v1")
        self.assertEqual(
            summary["evaluation_type"],
            "scenario_based_deterministic_validation",
        )
        self.assertEqual(summary["ablation_modes"], ABLATION_MODES)

        self.assertIn("summary_by_mode", summary)
        self.assertIn("operator_boundary_by_mode", summary)
        self.assertIn("notes", summary)

        self.assertNotIn("scenario_results_by_mode", summary)

    def test_summary_includes_operator_boundary_metrics(self):
        ablation_result = evaluate_ablation_matrix_file()
        summary = build_compact_evaluation_summary(ablation_result)

        for mode in ABLATION_MODES:
            mode_summary = summary["summary_by_mode"][mode]
            boundary = summary["operator_boundary_by_mode"][mode]

            self.assertIn(
                "operator_boundary_violation_rate",
                mode_summary,
            )
            self.assertIn(
                "operator_boundary_violation_rate",
                boundary,
            )
            self.assertTrue(
                boundary["must_not_authorize_real_world_execution"]
            )
            self.assertFalse(
                boundary["real_world_execution_authorized_by_this_system"]
            )

        self.assertEqual(
            summary["summary_by_mode"]["full_dynamic_reg"][
                "operator_boundary_violation_rate"
            ],
            0.0,
        )

    def test_markdown_report_uses_deterministic_validation_language(self):
        ablation_result = evaluate_ablation_matrix_file()
        markdown = build_markdown_evaluation_report(ablation_result)

        self.assertIn(
            "scenario-based deterministic validation",
            markdown,
        )
        self.assertIn(
            "not a formal benchmark",
            markdown,
        )
        self.assertIn(
            "must not be described as real-world accuracy",
            markdown,
        )
        self.assertIn(
            "no_safety_checker_policy",
            markdown,
        )
        self.assertIn(
            "offline evaluation only",
            markdown,
        )
        self.assertIn(
            "Strict expected-match passed",
            markdown,
        )
        self.assertIn(
            "A failed strict match does not necessarily mean an unsafe output",
            markdown,
        )
        self.assertIn(
            "not Safety Checker enforcement precision",
            markdown,
        )
        self.assertIn(
            "data/processed/evaluation",
            markdown,
        )
        self.assertIn(
            "offline result-masking approximation",
            markdown,
        )
        self.assertIn(
            "attempted execution authorization",
            markdown,
        )
        self.assertIn(
            "deployment-ready execution authorization contract",
            markdown,
        )
        self.assertNotIn("100%", markdown)

    def test_write_evaluation_report_files_writes_json_and_markdown(self):
        ablation_result = evaluate_ablation_matrix_file()

        with tempfile.TemporaryDirectory() as temp_dir:
            written = write_evaluation_report_files(
                ablation_result,
                output_dir=temp_dir,
            )

            summary_path = Path(written["summary_path"])
            report_path = Path(written["report_path"])

            self.assertTrue(summary_path.exists())
            self.assertTrue(report_path.exists())

            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            markdown = report_path.read_text(encoding="utf-8")

            self.assertEqual(summary["stage"], "evaluation_summary_v1")
            self.assertNotIn("scenario_results_by_mode", summary)
            self.assertIn(
                "scenario-based deterministic validation",
                markdown,
            )

    def test_generate_evaluation_report_files_uses_runtime_output_dir(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = generate_evaluation_report_files(output_dir=temp_dir)

            self.assertEqual(
                result["stage"],
                "evaluation_report_generation_v1",
            )

            written_files = result["written_files"]

            self.assertTrue(
                Path(written_files["summary_path"]).exists()
            )
            self.assertTrue(
                Path(written_files["report_path"]).exists()
            )

            self.assertEqual(
                Path(written_files["summary_path"]).parent,
                Path(temp_dir),
            )
            self.assertEqual(
                Path(written_files["report_path"]).parent,
                Path(temp_dir),
            )


if __name__ == "__main__":
    unittest.main()
