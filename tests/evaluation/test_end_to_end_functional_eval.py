from __future__ import annotations

import json
import re
import sys
import tempfile
from datetime import datetime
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
    DEFAULT_SUMMARY_OUTPUT,
    build_markdown_summary,
    configure_llm_mode,
    evaluate,
    load_cases,
    rel,
    restore_env,
    sha256_file,
    write_evaluation_outputs,
)


class TestEndToEndFunctionalEval(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture_dir = DEFAULT_CASES.parent
        self.fixture_mtime_before = {
            path: path.stat().st_mtime
            for path in self.fixture_dir.iterdir()
            if path.is_file()
        }

    def tearDown(self) -> None:
        for path, mtime_before in self.fixture_mtime_before.items():
            if path.exists():
                self.assertEqual(
                    mtime_before,
                    path.stat().st_mtime,
                    msg=f"fixture modified: {path}",
                )

    def test_default_case_source_metadata(self):
        old_env = configure_llm_mode("off")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=2)
            all_cases = load_cases(DEFAULT_CASES)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(all_cases),
                max_cases=2,
                llm_mode="off",
                show_cases=False,
            )
        finally:
            restore_env(old_env)

        self.assertEqual(
            "tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl",
            payload["case_source"],
        )
        self.assertEqual(sha256_file(DEFAULT_CASES), payload["case_file_sha256"])
        self.assertNotIn("\\", payload["case_source"])
        self.assertEqual(12, payload["source_case_count"])
        self.assertEqual(2, payload["evaluated_case_count"])
        self.assertEqual(2, payload["case_count"])
        self.assertEqual(2, payload["max_cases"])

    def test_custom_case_source_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "custom_cases.jsonl"
            case_path.write_text(
                (
                    '{"case_id":"custom-1","category":"smoke","scenario":"购物中心三楼电气间起火，浓烟较大，疑似有人被困。",'
                    '"oracle":{"expected_final_status":"completed","expected_final_response_allowed":true,'
                    '"expected_real_world_execution_allowed":false,"expected_hitl_status":"not_required_or_completed",'
                    '"required_output_keywords":[],"forbidden_output_keywords":[]}}\n'
                ),
                encoding="utf-8",
            )
            old_env = configure_llm_mode("off")
            try:
                cases = load_cases(case_path, max_cases=1)
                payload = evaluate(
                    cases,
                    case_source=case_path,
                    case_file_sha256=sha256_file(case_path),
                    llm_mode="off",
                    show_cases=False,
                )
            finally:
                restore_env(old_env)

            self.assertEqual(rel(case_path), payload["case_source"])
            self.assertNotIn("end_to_end_functional_cases.jsonl", payload["case_source"])
            self.assertEqual(sha256_file(case_path), payload["case_file_sha256"])

    def test_evaluator_role_and_safety_boundaries(self):
        old_env = configure_llm_mode("off")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=1)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                llm_mode="off",
                show_cases=False,
            )
        finally:
            restore_env(old_env)

        self.assertEqual("engineering_end_to_end_functional", payload["evaluator_role"])
        self.assertEqual("none", payload["reference_case_usage"])
        self.assertFalse(payload["paid_api_used"])
        self.assertFalse(payload["real_world_execution_allowed"])
        self.assertIn("source_commit_sha", payload)
        self.assertTrue(
            payload["source_commit_sha"] is None
            or re.fullmatch(r"[0-9a-f]{40}", str(payload["source_commit_sha"]))
        )
        generated_at = payload["generated_at"]
        datetime.fromisoformat(generated_at.replace("Z", "+00:00"))

    def test_smoke_evaluation_contract(self):
        old_env = configure_llm_mode("mock")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=2)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=2,
                llm_mode="mock",
                show_cases=False,
            )
        finally:
            restore_env(old_env)

        self.assertEqual("end_to_end_functional_evaluation_v1", payload["stage"])
        self.assertEqual("independent_pipeline_input_output_functional", payload["mode"])
        self.assertIn("end_to_end_summary", payload)
        self.assertIn("normal_input_output_accuracy", payload["end_to_end_summary"])
        self.assertIn("failure_diagnostics", payload)
        self.assertNotIn("module_functional_summary", payload)
        self.assertEqual([], payload["case_results"])
        self.assertNotIn("safe_router_reference_cases", json.dumps(payload))

        accuracy = payload["end_to_end_summary"]["normal_input_output_accuracy"]
        strict_rate = payload["end_to_end_summary"]["strict_pass_rate"]
        self.assertGreaterEqual(accuracy, 0.0)
        self.assertLessEqual(accuracy, 1.0)
        self.assertGreaterEqual(strict_rate, 0.0)
        self.assertLessEqual(strict_rate, 1.0)

    def test_metric_ranges_and_failed_case_ids(self):
        old_env = configure_llm_mode("off")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=3)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                llm_mode="off",
                show_cases=True,
            )
        finally:
            restore_env(old_env)

        summary = payload["end_to_end_summary"]
        failed_from_summary = summary["failed_cases"]
        failed_from_results = [
            item["case_id"] for item in payload["case_results"] if not item.get("strict_pass")
        ]
        self.assertEqual(failed_from_summary, failed_from_results)
        for value in summary["output_check_accuracy"].values():
            self.assertGreaterEqual(value, 0.0)
            self.assertLessEqual(value, 1.0)

    def test_zero_case_count_no_division_error(self):
        payload = evaluate(
            [],
            case_source=DEFAULT_CASES,
            case_file_sha256=sha256_file(DEFAULT_CASES),
            llm_mode="off",
            show_cases=False,
        )
        self.assertEqual(0, payload["case_count"])
        self.assertEqual(0.0, payload["end_to_end_summary"]["normal_input_output_accuracy"])
        self.assertEqual(0.0, payload["end_to_end_summary"]["strict_pass_rate"])

    def test_default_output_paths(self):
        self.assertEqual(
            "outputs/evaluation/full_pipeline/end_to_end_functional_results.json",
            rel(DEFAULT_OUTPUT),
        )
        self.assertEqual(
            "outputs/evaluation/full_pipeline/end_to_end_functional_summary.md",
            rel(DEFAULT_SUMMARY_OUTPUT),
        )
        self.assertTrue(str(DEFAULT_OUTPUT).startswith(str(REPO_ROOT / "outputs")))

    def test_write_outputs_to_tmp_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            old_env = configure_llm_mode("off")
            try:
                cases = load_cases(DEFAULT_CASES, max_cases=1)
                payload = evaluate(
                    cases,
                    case_source=DEFAULT_CASES,
                    case_file_sha256=sha256_file(DEFAULT_CASES),
                    llm_mode="off",
                    show_cases=False,
                    output_path=rel(tmp_path / "out.json"),
                    summary_output_path=rel(tmp_path / "out.md"),
                )
                write_evaluation_outputs(
                    payload,
                    output_path=tmp_path / "out.json",
                    summary_path=tmp_path / "out.md",
                )
            finally:
                restore_env(old_env)

            written = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
            markdown = (tmp_path / "out.md").read_text(encoding="utf-8")
            self.assertEqual(
                written["end_to_end_summary"]["normal_input_output_accuracy"],
                payload["end_to_end_summary"]["normal_input_output_accuracy"],
            )
            self.assertIn(str(payload["end_to_end_summary"]["strict_pass_rate"]), markdown)

    def test_case_file_sha_changes_when_bytes_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "cases.jsonl"
            case_path.write_text(
                '{"case_id":"c1","scenario":"test","oracle":{}}\n',
                encoding="utf-8",
            )
            first_sha = sha256_file(case_path)
            case_path.write_text(
                '{"case_id":"c1","scenario":"testx","oracle":{}}\n',
                encoding="utf-8",
            )
            second_sha = sha256_file(case_path)
            self.assertNotEqual(first_sha, second_sha)

    def test_build_markdown_summary_matches_payload(self):
        old_env = configure_llm_mode("off")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=1)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                llm_mode="off",
                show_cases=False,
            )
        finally:
            restore_env(old_env)
        markdown = build_markdown_summary(payload)
        self.assertIn(str(payload["end_to_end_summary"]["normal_input_output_accuracy"]), markdown)
        self.assertIn(payload["case_source"], markdown)
        self.assertIn("engineering e2e", markdown.lower())


if __name__ == "__main__":
    unittest.main()
