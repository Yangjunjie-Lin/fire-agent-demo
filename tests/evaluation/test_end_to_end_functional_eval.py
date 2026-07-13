from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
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
    PairedOutputWriteError,
    build_markdown_summary,
    configure_llm_mode,
    describe_case_source,
    describe_output_path,
    evaluate,
    load_cases,
    rel,
    restore_env,
    sha256_file,
    write_evaluation_outputs,
)
from scripts.evaluation.full_pipeline import eval_end_to_end_functional as e2e_module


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

    def _zero_case_payload(self) -> dict:
        return evaluate(
            [],
            case_source=DEFAULT_CASES,
            case_file_sha256=sha256_file(DEFAULT_CASES),
            source_case_count=len(load_cases(DEFAULT_CASES)),
            max_cases=0,
            llm_mode="off",
            show_cases=False,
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
        self.assertEqual("end_to_end_functional_cases.jsonl", payload["case_source_name"])
        self.assertFalse(payload["case_source_is_external"])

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

            self.assertEqual("external:custom_cases.jsonl", payload["case_source"])
            self.assertEqual("custom_cases.jsonl", payload["case_source_name"])
            self.assertTrue(payload["case_source_is_external"])
            self.assertNotIn("end_to_end_functional_cases.jsonl", payload["case_source"])
            self.assertNotIn(tmp, json.dumps(payload, ensure_ascii=False))
            self.assertEqual(sha256_file(case_path), payload["case_file_sha256"])

    def test_describe_case_source_internal_and_external(self):
        internal = describe_case_source(DEFAULT_CASES)
        self.assertEqual(
            "tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl",
            internal["case_source"],
        )
        self.assertEqual("end_to_end_functional_cases.jsonl", internal["case_source_name"])
        self.assertFalse(internal["case_source_is_external"])

        with tempfile.TemporaryDirectory() as tmp:
            external_path = Path(tmp) / "custom_cases.jsonl"
            external_path.write_text('{"case_id":"c1","scenario":"test","oracle":{}}\n', encoding="utf-8")
            external = describe_case_source(external_path)
            self.assertEqual("external:custom_cases.jsonl", external["case_source"])
            self.assertEqual("custom_cases.jsonl", external["case_source_name"])
            self.assertTrue(external["case_source_is_external"])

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
        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                raise AssertionError("zero-case evaluation must not run the full pipeline")

        with patch(
            "scripts.evaluation.full_pipeline.eval_end_to_end_functional.load_core_pipeline",
            return_value=_Core(),
        ):
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
        self.assertEqual(0, payload["case_count"])
        self.assertEqual(12, payload["source_case_count"])
        self.assertEqual(0, payload["evaluated_case_count"])
        self.assertEqual(0, payload["max_cases"])
        self.assertEqual(0.0, payload["end_to_end_summary"]["normal_input_output_accuracy"])
        self.assertEqual(0.0, payload["end_to_end_summary"]["strict_pass_rate"])

    def test_load_cases_max_cases_contract(self):
        all_cases = load_cases(DEFAULT_CASES)
        self.assertEqual(12, len(all_cases))
        self.assertEqual(3, len(load_cases(DEFAULT_CASES, max_cases=3)))
        self.assertEqual([], load_cases(DEFAULT_CASES, max_cases=0))
        with self.assertRaisesRegex(ValueError, "max_cases must be non-negative"):
            load_cases(DEFAULT_CASES, max_cases=-1)
        with self.assertRaisesRegex(ValueError, "max_cases must be a non-negative integer or None"):
            load_cases(DEFAULT_CASES, max_cases=True)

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

    def test_describe_output_path_internal_and_external(self):
        internal = describe_output_path(DEFAULT_OUTPUT)
        self.assertEqual(
            "outputs/evaluation/full_pipeline/end_to_end_functional_results.json",
            internal["path"],
        )
        self.assertEqual("end_to_end_functional_results.json", internal["name"])
        self.assertFalse(internal["is_external"])

        with tempfile.TemporaryDirectory() as tmp:
            external = describe_output_path(Path(tmp) / "result.json")
            self.assertEqual("external:result.json", external["path"])
            self.assertEqual("result.json", external["name"])
            self.assertTrue(external["is_external"])
            self.assertNotIn(tmp, json.dumps(external, ensure_ascii=False))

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
                    output_path=describe_output_path(tmp_path / "out.json")["path"],
                    summary_output_path=describe_output_path(tmp_path / "out.md")["path"],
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
            self.assertNotIn(tmp, json.dumps(written, ensure_ascii=False))
            self.assertNotIn(tmp, markdown)

    def test_write_outputs_creates_split_parent_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
            json_path = tmp_path / "json" / "nested" / "result.json"
            summary_path = tmp_path / "markdown" / "nested" / "report.md"
            write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertTrue(json_path.is_file())
            self.assertTrue(summary_path.is_file())
            written = json.loads(json_path.read_text(encoding="utf-8"))
            markdown = summary_path.read_text(encoding="utf-8")
            self.assertEqual(written["evaluated_case_count"], payload["evaluated_case_count"])
            self.assertIn(str(payload["end_to_end_summary"]["strict_pass_rate"]), markdown)

    def test_paired_output_write_overwrites_existing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            json_path.parent.mkdir(parents=True)
            summary_path.parent.mkdir(parents=True)
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.write_text("old summary", encoding="utf-8")
            write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertEqual(0, json.loads(json_path.read_text(encoding="utf-8"))["evaluated_case_count"])
            self.assertIn("Engineering End-to-End", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_identical_target_before_mkdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target = tmp_path / "missing" / "result.json"
            with self.assertRaisesRegex(
                ValueError,
                "JSON output and Markdown summary must use different target paths",
            ):
                write_evaluation_outputs(payload, output_path=target, summary_path=target)
            self.assertFalse(target.parent.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_relative_path_aliases_before_mkdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            output_path = tmp_path / "outputs" / "." / "result.json"
            summary_path = tmp_path / "outputs" / "result.json"
            with self.assertRaisesRegex(
                ValueError,
                "JSON output and Markdown summary must use different target paths",
            ):
                write_evaluation_outputs(payload, output_path=output_path, summary_path=summary_path)
            self.assertFalse((tmp_path / "outputs").exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_parent_segment_alias_before_mkdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            output_path = tmp_path / "outputs" / "a" / ".." / "result.json"
            summary_path = tmp_path / "outputs" / "result.json"
            with self.assertRaisesRegex(
                ValueError,
                "JSON output and Markdown summary must use different target paths",
            ):
                write_evaluation_outputs(payload, output_path=output_path, summary_path=summary_path)
            self.assertFalse((tmp_path / "outputs").exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_relative_and_absolute_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            old_cwd = Path.cwd()
            os.chdir(tmp_path)
            try:
                with self.assertRaisesRegex(
                    ValueError,
                    "JSON output and Markdown summary must use different target paths",
                ):
                    write_evaluation_outputs(
                        payload,
                        output_path=Path("result.json"),
                        summary_path=tmp_path / "result.json",
                    )
            finally:
                os.chdir(old_cwd)
            self.assertFalse((tmp_path / "result.json").exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_same_target_does_not_modify_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target = tmp_path / "result.json"
            target.write_text("old payload", encoding="utf-8")
            with self.assertRaisesRegex(
                ValueError,
                "JSON output and Markdown summary must use different target paths",
            ):
                write_evaluation_outputs(payload, output_path=target, summary_path=target)
            self.assertEqual("old payload", target.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_symlink_alias_when_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target = tmp_path / "result.json"
            link = tmp_path / "linked-result.json"
            target.write_text("old payload", encoding="utf-8")
            try:
                link.symlink_to(target)
            except (NotImplementedError, OSError) as exc:
                self.skipTest(f"symlink creation unavailable: {exc}")
            with self.assertRaisesRegex(
                ValueError,
                "JSON output and Markdown summary must use different target paths",
            ):
                write_evaluation_outputs(payload, output_path=link, summary_path=target)
            self.assertEqual("old payload", target.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_cli_rejects_same_target_without_success_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "same-target.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    "scripts/evaluation/full_pipeline/eval_end_to_end_functional.py",
                    "--llm-mode",
                    "off",
                    "--max-cases",
                    "0",
                    "--output",
                    str(target),
                    "--summary-output",
                    str(tmp_path / "." / "same-target.json"),
                    "--summary-only",
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertNotEqual(0, completed.returncode)
            self.assertIn(
                "JSON output and Markdown summary must use different target paths",
                completed.stderr,
            )
            self.assertNotIn("end_to_end_summary", completed.stdout)
            self.assertFalse(target.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_allows_different_files_in_same_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertTrue(json_path.is_file())
            self.assertTrue(summary_path.is_file())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_paired_output_write_temp_failure_leaves_targets_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            json_path.parent.mkdir(parents=True)
            summary_path.parent.mkdir(parents=True)
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.write_text("old summary", encoding="utf-8")

            def _fail_summary_write(path: Path, text: str) -> None:
                if path.parent == summary_path.parent:
                    raise OSError("forced summary temp write failure")
                path.write_text(text, encoding="utf-8")

            with patch.object(e2e_module, "_write_text", side_effect=_fail_summary_write):
                with self.assertRaises(OSError):
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_paired_output_cleanup_failure_reports_temp_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"

            def _fail_temp_cleanup(path: Path) -> None:
                if path.name.endswith(".tmp"):
                    raise OSError("forced temp cleanup failure")
                path.unlink()

            with patch.object(e2e_module, "_remove_if_exists", side_effect=_fail_temp_cleanup):
                with self.assertRaises(PairedOutputWriteError) as raised:
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            message = str(raised.exception)
            self.assertIn("paired output temp cleanup failed", message)
            self.assertIn("forced temp cleanup failure", message)
            self.assertIn(".result.json.", message)
            self.assertIn(".report.md.", message)

    def test_paired_output_temp_write_and_cleanup_failures_are_combined(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            json_path.parent.mkdir(parents=True)
            summary_path.parent.mkdir(parents=True)
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.write_text("old summary", encoding="utf-8")

            def _fail_summary_write(path: Path, text: str) -> None:
                if path.parent == summary_path.parent:
                    raise OSError("forced summary temp write failure")
                path.write_text(text, encoding="utf-8")

            def _fail_temp_cleanup(path: Path) -> None:
                if path.name.endswith(".tmp"):
                    raise OSError("forced temp cleanup failure")
                path.unlink()

            with patch.object(e2e_module, "_write_text", side_effect=_fail_summary_write):
                with patch.object(e2e_module, "_remove_if_exists", side_effect=_fail_temp_cleanup):
                    with self.assertRaises(PairedOutputWriteError) as raised:
                        write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            message = str(raised.exception)
            self.assertIn("paired output write failed", message)
            self.assertIn("forced summary temp write failure", message)
            self.assertIn("temp cleanup failed", message)
            self.assertIn("forced temp cleanup failure", message)
            self.assertIsInstance(raised.exception.__cause__, OSError)
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))

    def test_paired_output_write_markdown_replace_failure_rolls_back_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            json_path.parent.mkdir(parents=True)
            summary_path.parent.mkdir(parents=True)
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.write_text("old summary", encoding="utf-8")

            def _fail_summary_replace(source: Path, target: Path) -> None:
                if target == summary_path:
                    raise OSError("forced summary replace failure")
                Path(target).write_bytes(Path(source).read_bytes())
                Path(source).unlink()

            with patch.object(e2e_module, "_replace_file", side_effect=_fail_summary_replace):
                with self.assertRaises(OSError):
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_paired_output_write_markdown_replace_failure_removes_new_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"

            def _fail_summary_replace(source: Path, target: Path) -> None:
                if target == summary_path:
                    raise OSError("forced summary replace failure")
                Path(target).write_bytes(Path(source).read_bytes())
                Path(source).unlink()

            with patch.object(e2e_module, "_replace_file", side_effect=_fail_summary_replace):
                with self.assertRaises(OSError):
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertFalse(json_path.exists())
            self.assertFalse(summary_path.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_paired_output_write_rollback_failure_reports_combined_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_case_count=len(load_cases(DEFAULT_CASES)),
                max_cases=0,
                llm_mode="off",
                show_cases=False,
            )
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"

            def _fail_summary_replace(source: Path, target: Path) -> None:
                if target == summary_path:
                    raise OSError("forced summary replace failure")
                Path(target).write_bytes(Path(source).read_bytes())
                Path(source).unlink()

            with patch.object(e2e_module, "_replace_file", side_effect=_fail_summary_replace):
                with patch.object(e2e_module, "_remove_if_exists", side_effect=OSError("forced rollback failure")):
                    with self.assertRaises(PairedOutputWriteError) as raised:
                        write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            message = str(raised.exception)
            self.assertIn("forced summary replace failure", message)
            self.assertIn("forced rollback failure", message)
            self.assertIn("rollback failed", message)
            self.assertIn("temp cleanup failed", message)
            self.assertIsInstance(raised.exception.__cause__, OSError)

    def test_paired_output_replace_failure_and_cleanup_failure_are_combined(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"

            def _fail_summary_replace(source: Path, target: Path) -> None:
                if target == summary_path:
                    raise OSError("forced summary replace failure")
                Path(target).write_bytes(Path(source).read_bytes())
                Path(source).unlink()

            def _fail_temp_cleanup(path: Path) -> None:
                if path.name.endswith(".tmp"):
                    raise OSError("forced temp cleanup failure")
                path.unlink()

            with patch.object(e2e_module, "_replace_file", side_effect=_fail_summary_replace):
                with patch.object(e2e_module, "_remove_if_exists", side_effect=_fail_temp_cleanup):
                    with self.assertRaises(PairedOutputWriteError) as raised:
                        write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            message = str(raised.exception)
            self.assertIn("paired output write failed", message)
            self.assertIn("forced summary replace failure", message)
            self.assertIn("temp cleanup failed", message)
            self.assertIn("forced temp cleanup failure", message)
            self.assertIsInstance(raised.exception.__cause__, OSError)

    def test_cli_zero_cases_no_write_does_not_create_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            completed = subprocess.run(
                [
                    sys.executable,
                    "scripts/evaluation/full_pipeline/eval_end_to_end_functional.py",
                    "--llm-mode",
                    "off",
                    "--max-cases",
                    "0",
                    "--output",
                    str(json_path),
                    "--summary-output",
                    str(summary_path),
                    "--no-write",
                    "--summary-only",
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(0, completed.returncode, completed.stderr)
            payload = json.loads(completed.stdout)
            self.assertEqual(12, payload["source_case_count"])
            self.assertEqual(0, payload["evaluated_case_count"])
            self.assertEqual(0, payload["max_cases"])
            self.assertFalse(json_path.exists())
            self.assertFalse(summary_path.exists())
            self.assertFalse(json_path.parent.exists())
            self.assertFalse(summary_path.parent.exists())

    def test_cli_external_output_paths_are_redacted(self):
        with tempfile.TemporaryDirectory() as json_tmp, tempfile.TemporaryDirectory() as summary_tmp:
            json_path = Path(json_tmp) / "result.json"
            summary_path = Path(summary_tmp) / "report.md"
            completed = subprocess.run(
                [
                    sys.executable,
                    "scripts/evaluation/full_pipeline/eval_end_to_end_functional.py",
                    "--llm-mode",
                    "off",
                    "--max-cases",
                    "1",
                    "--output",
                    str(json_path),
                    "--summary-output",
                    str(summary_path),
                    "--summary-only",
                ],
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(0, completed.returncode, completed.stderr)
            payload = json.loads(completed.stdout)
            written = json.loads(json_path.read_text(encoding="utf-8"))
            markdown = summary_path.read_text(encoding="utf-8")
            self.assertEqual("external:result.json", payload["output_path"])
            self.assertEqual("external:report.md", payload["summary_output_path"])
            self.assertTrue(payload["output_path_is_external"])
            self.assertTrue(payload["summary_output_path_is_external"])
            for text in (completed.stdout, json.dumps(written, ensure_ascii=False), markdown):
                self.assertNotIn(json_tmp, text)
                self.assertNotIn(summary_tmp, text)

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

    def test_external_same_name_cases_use_sha_identity(self):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            left_case = Path(left) / "custom_cases.jsonl"
            right_case = Path(right) / "custom_cases.jsonl"
            left_case.write_text('{"case_id":"c1","scenario":"test","oracle":{}}\n', encoding="utf-8")
            right_case.write_text('{"case_id":"c1","scenario":"changed","oracle":{}}\n', encoding="utf-8")
            self.assertEqual("external:custom_cases.jsonl", describe_case_source(left_case)["case_source"])
            self.assertEqual("external:custom_cases.jsonl", describe_case_source(right_case)["case_source"])
            self.assertNotEqual(sha256_file(left_case), sha256_file(right_case))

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
