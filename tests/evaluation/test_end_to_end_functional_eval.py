from __future__ import annotations

import contextlib
import hashlib
import inspect
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timezone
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
    EvaluationRuntimeIsolationError,
    METRIC_CONTRACT_VERSION,
    OutputFileSnapshot,
    OutputTargetPreflight,
    PairedOutputWriteError,
    assert_case_source_binding_contract,
    assert_e2e_oracle_contract,
    assert_source_provenance_contract,
    assert_worktree_provenance_contract,
    audit_case_runtime_isolation,
    build_markdown_summary,
    build_output_checks,
    capture_source_provenance,
    configure_agent_brain_mode,
    describe_case_source,
    describe_output_path,
    evaluate,
    evaluate_from_case_path,
    evaluate_preloaded_cases,
    evaluation_agent_brain_runtime,
    load_case_bundle,
    load_cases,
    preflight_evaluation_output_targets,
    rel,
    restore_env,
    summarize,
    validate_case_source_binding,
    validate_and_normalize_cases,
    validate_e2e_oracle,
    validate_source_provenance,
    validate_worktree_provenance,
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

    def _valid_source_provenance(self, **overrides) -> dict:
        sha = "0123456789abcdef0123456789abcdef01234567"
        provenance = {
            "source_commit_sha": sha,
            "source_commit_sha_after": sha,
            "source_commit_error": None,
            "source_commit_after_error": None,
            "source_commit_stable_during_capture": True,
            "source_commit_stability_error": None,
            "source_tree_clean_at_start": True,
            "dirty_path_count": 0,
            "git_status_entry_count": 0,
            "worktree_provenance_error": None,
            "provenance_captured_at": "2026-07-14T00:00:00+00:00",
            "provenance_capture_phase": "before_evaluation",
            "provenance_capture_scope": "preloaded_cases_entry",
            "commit_exact_reproduction_claimed": True,
            "commit_exact_reproduction_scope": "git_visible_repository_state",
        }
        provenance.update(overrides)
        return provenance

    def _valid_oracle(self, **overrides) -> dict:
        oracle = {
            "expected_final_status": "final_assistive_response_ready",
            "expected_final_response_allowed": True,
            "expected_real_world_execution_allowed": False,
            "expected_hitl_status": "not_required_or_completed",
            "expected_visible_tools": [],
            "expected_visible_routing_decisions": [],
            "required_output_keywords": [],
            "forbidden_output_keywords": [],
        }
        oracle.update(overrides)
        return oracle

    def _valid_case(self, case_id="case-1", scenario="valid scenario", **overrides) -> dict:
        case = {
            "case_id": case_id,
            "scenario": scenario,
            "oracle": self._valid_oracle(),
        }
        case.update(overrides)
        return case

    def _case_bytes(self, case_id: str, scenario: str) -> bytes:
        return (json.dumps(self._valid_case(case_id, scenario)) + "\n").encode("utf-8")

    def _runtime_payload(self, mode: str) -> dict:
        is_mock = mode == "llm_mock"
        return {
            "agent_output": {
                "agent_brain_mode": mode,
                "llm_status": "mock" if is_mock else "not_requested",
                "llm_provider": "mock" if is_mock else None,
                "llm_model": "constrained-deterministic-mock-v1" if is_mock else None,
            },
            "llm_call_count": 1 if is_mock else 0,
            "llm_callers": ["agent_brain"] if is_mock else [],
            "disabled_modules": [],
        }

    def _zero_case_payload(self) -> dict:
        return evaluate(
            [],
            case_source=DEFAULT_CASES,
            case_file_sha256=sha256_file(DEFAULT_CASES),
            source_provenance=self._valid_source_provenance(),
            max_cases=0,
            agent_brain_mode="deterministic",
            show_cases=False,
        )

    def _mock_git_run(
        self,
        *,
        status_stdout: str = "",
        status_error: Exception | None = None,
        sha_error: Exception | None = None,
        sha_after_error: Exception | None = None,
        sha: str = "0123456789abcdef0123456789abcdef01234567",
        sha_after: str | None = None,
    ):
        rev_parse_calls = 0

        def _run(args, **_kwargs):
            nonlocal rev_parse_calls
            command = list(args)
            if command == ["git", "rev-parse", "HEAD"]:
                error = sha_error if rev_parse_calls == 0 else sha_after_error
                value = sha if rev_parse_calls == 0 else sha_after or sha
                rev_parse_calls += 1
                if error is not None:
                    raise error
                return subprocess.CompletedProcess(command, 0, stdout=f"{value}\n", stderr="")
            if command == ["git", "status", "--porcelain"]:
                if status_error is not None:
                    raise status_error
                return subprocess.CompletedProcess(command, 0, stdout=status_stdout, stderr="")
            raise AssertionError(f"unexpected subprocess command: {command}")

        return _run

    def test_cli_captures_provenance_before_case_loading_and_llm_configuration(self):
        events: list[str] = []
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )

        def _capture(*, capture_scope):
            self.assertEqual("case_path_entry", capture_scope)
            events.append("capture")
            return provenance

        def _load_case_bundle(_path):
            events.append("load_case_bundle")
            return object()

        def _configure(_mode):
            events.append("configure_agent_brain_mode")
            return {}

        def _evaluate(*_args, **kwargs):
            events.append("evaluate_bundle")
            self.assertIs(kwargs["source_provenance"], provenance)
            return {"paid_api_used": False, "real_world_execution_allowed": False}

        argv = ["eval_end_to_end_functional.py", "--max-cases", "0", "--no-write"]
        with patch.object(e2e_module, "capture_source_provenance", side_effect=_capture):
            with patch.object(
                e2e_module, "load_case_bundle", side_effect=_load_case_bundle
            ):
                with patch.object(e2e_module, "configure_agent_brain_mode", side_effect=_configure):
                    with patch.object(
                        e2e_module,
                        "_evaluate_loaded_case_bundle",
                        side_effect=_evaluate,
                    ):
                        with patch.object(e2e_module, "restore_env"):
                            with patch.object(sys, "argv", argv):
                                with contextlib.redirect_stdout(io.StringIO()):
                                    e2e_module.main()

        self.assertEqual("capture", events[0])
        self.assertLess(events.index("capture"), events.index("load_case_bundle"))
        self.assertLess(events.index("capture"), events.index("configure_agent_brain_mode"))
        self.assertLess(events.index("capture"), events.index("evaluate_bundle"))

    def test_cli_output_preflight_precedes_case_llm_and_pipeline_activity(self):
        events: list[str] = []
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            resolved_output = output_path.resolve()
            resolved_summary = summary_path.resolve()
            absent_snapshot = OutputFileSnapshot(False, None, None, None)
            output_preflight = OutputTargetPreflight(
                output_path=output_path,
                summary_path=summary_path,
                resolved_output=resolved_output,
                resolved_summary=resolved_summary,
                output_identity_key=e2e_module._path_identity_key(resolved_output),
                summary_identity_key=e2e_module._path_identity_key(resolved_summary),
                output_snapshot=absent_snapshot,
                summary_snapshot=absent_snapshot,
            )

            def _capture(*, capture_scope):
                events.append("capture")
                self.assertEqual("case_path_entry", capture_scope)
                return provenance

            def _preflight(**_kwargs):
                events.append("preflight")
                return output_preflight

            argv = [
                "eval_end_to_end_functional.py",
                "--max-cases",
                "0",
                "--output",
                str(output_path),
                "--summary-output",
                str(summary_path),
            ]
            with patch.object(e2e_module, "capture_source_provenance", side_effect=_capture):
                with patch.object(
                    e2e_module,
                    "preflight_evaluation_output_targets",
                    side_effect=_preflight,
                ):
                    with patch.object(
                        e2e_module,
                        "load_case_bundle",
                        side_effect=lambda _path: events.append("load_case_bundle")
                        or object(),
                    ):
                        with patch.object(
                            e2e_module,
                            "configure_agent_brain_mode",
                            side_effect=lambda _mode: events.append("configure_llm") or {},
                        ):
                            with patch.object(
                                e2e_module,
                                "_evaluate_loaded_case_bundle",
                                side_effect=lambda *_args, **_kwargs: events.append("evaluate_bundle") or {},
                            ):
                                with patch.object(e2e_module, "restore_env"):
                                        with patch.object(
                                            e2e_module,
                                            "write_evaluation_outputs",
                                            side_effect=lambda *_args, **_kwargs: events.append("write"),
                                        ):
                                            with patch.object(sys, "argv", argv):
                                                with contextlib.redirect_stdout(io.StringIO()):
                                                    e2e_module.main()

        self.assertEqual("capture", events[0])
        self.assertLess(events.index("preflight"), events.index("load_case_bundle"))
        self.assertLess(events.index("preflight"), events.index("configure_llm"))
        self.assertLess(events.index("preflight"), events.index("evaluate_bundle"))
        self.assertLess(events.index("evaluate_bundle"), events.index("write"))

    def test_cli_invalid_targets_fail_before_any_evaluation_activity(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            directory_target = tmp_path / "not-a-file"
            directory_target.mkdir()
            requests = (
                (directory_target, tmp_path / "report.md", PairedOutputWriteError),
                (tmp_path / "same.out", tmp_path / "same.out", ValueError),
            )
            for output_path, summary_path, error_type in requests:
                with self.subTest(error_type=error_type.__name__):
                    argv = [
                        "eval_end_to_end_functional.py",
                        "--agent-brain-mode",
                        "llm_mock",
                        "--output",
                        str(output_path),
                        "--summary-output",
                        str(summary_path),
                    ]
                    stdout = io.StringIO()
                    with patch.object(
                        e2e_module,
                        "capture_source_provenance",
                        return_value=provenance,
                    ):
                        with patch.object(
                            e2e_module, "sha256_file", side_effect=AssertionError
                        ):
                            with patch.object(
                                e2e_module, "load_cases", side_effect=AssertionError
                            ):
                                with patch.object(
                                    e2e_module,
                                    "configure_agent_brain_mode",
                                    side_effect=AssertionError,
                                ):
                                    with patch.object(
                                        e2e_module,
                                        "load_core_pipeline",
                                        side_effect=AssertionError,
                                    ):
                                        with patch.object(sys, "argv", argv):
                                            with contextlib.redirect_stdout(stdout):
                                                with self.assertRaises(error_type):
                                                    e2e_module.main()
                    self.assertEqual("", stdout.getvalue())
                    self.assertFalse(summary_path.exists())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_cli_no_write_skips_output_preflight(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        argv = ["eval_end_to_end_functional.py", "--no-write", "--max-cases", "0"]
        with patch.object(
            e2e_module, "capture_source_provenance", return_value=provenance
        ):
            with patch.object(
                e2e_module,
                "preflight_evaluation_output_targets",
                side_effect=AssertionError,
            ):
                with patch.object(
                    e2e_module,
                    "evaluate_from_case_path",
                    return_value={"paid_api_used": False},
                ):
                    with patch.object(sys, "argv", argv):
                        with contextlib.redirect_stdout(io.StringIO()):
                            e2e_module.main()

    def test_cli_unreadable_old_target_fails_before_case_and_llm_activity(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            output_path.write_text('{"old": true}', encoding="utf-8")
            path_class = type(output_path)
            original_read_bytes = path_class.read_bytes

            def _read_bytes(path_self):
                if path_self == output_path:
                    raise OSError("private unreadable detail")
                return original_read_bytes(path_self)

            argv = [
                "eval_end_to_end_functional.py",
                "--agent-brain-mode",
                "llm_mock",
                "--output",
                str(output_path),
                "--summary-output",
                str(summary_path),
            ]
            with patch.object(
                e2e_module, "capture_source_provenance", return_value=provenance
            ):
                with patch.object(
                    path_class, "read_bytes", autospec=True, side_effect=_read_bytes
                ):
                    with patch.object(e2e_module, "sha256_file", side_effect=AssertionError):
                        with patch.object(e2e_module, "load_cases", side_effect=AssertionError):
                            with patch.object(
                                e2e_module,
                                "configure_agent_brain_mode",
                                side_effect=AssertionError,
                            ):
                                with patch.object(
                                    e2e_module,
                                    "load_core_pipeline",
                                    side_effect=AssertionError,
                                ):
                                    with patch.object(sys, "argv", argv):
                                        with self.assertRaises(PairedOutputWriteError) as raised:
                                            e2e_module.main()
            self.assertNotIn("private unreadable detail", str(raised.exception))
            self.assertIsInstance(raised.exception.__cause__, OSError)
            self.assertEqual('{"old": true}', output_path.read_text(encoding="utf-8"))
            self.assertFalse(summary_path.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_cli_mocked_symlink_parent_fails_before_pipeline_loading(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_path = tmp_path / "result.json"
            linked_parent = tmp_path / "linked-parent"
            summary_path = linked_parent / "report.md"
            path_class = type(summary_path)
            original_is_symlink = path_class.is_symlink

            def _is_symlink(path_self):
                if path_self == linked_parent:
                    return True
                return original_is_symlink(path_self)

            argv = [
                "eval_end_to_end_functional.py",
                "--agent-brain-mode",
                "llm_mock",
                "--output",
                str(output_path),
                "--summary-output",
                str(summary_path),
            ]
            with patch.object(
                e2e_module, "capture_source_provenance", return_value=provenance
            ):
                with patch.object(
                    path_class, "is_symlink", autospec=True, side_effect=_is_symlink
                ):
                    with patch.object(e2e_module, "sha256_file", side_effect=AssertionError):
                        with patch.object(e2e_module, "load_cases", side_effect=AssertionError):
                            with patch.object(
                                e2e_module,
                                "configure_agent_brain_mode",
                                side_effect=AssertionError,
                            ):
                                with patch.object(
                                    e2e_module,
                                    "load_core_pipeline",
                                    side_effect=AssertionError,
                                ):
                                    with patch.object(sys, "argv", argv):
                                        with self.assertRaises(PairedOutputWriteError):
                                            e2e_module.main()
            self.assertFalse(output_path.exists())
            self.assertFalse(linked_parent.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_evaluate_requires_supplied_provenance(self):
        with self.assertRaises(TypeError):
            evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256="0" * 64,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

    def test_evaluate_uses_supplied_snapshot_without_git_requery(self):
        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                raise AssertionError("zero-case evaluation must not run cases")

        with patch.object(e2e_module, "capture_source_provenance", side_effect=AssertionError):
            with patch.object(e2e_module, "resolve_source_commit_sha", side_effect=AssertionError):
                with patch.object(e2e_module, "resolve_worktree_provenance", side_effect=AssertionError):
                    with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
                        payload = evaluate(
                            [],
                            case_source=DEFAULT_CASES,
                            case_file_sha256="0" * 64,
                            source_provenance=self._valid_source_provenance(),
                            agent_brain_mode="deterministic",
                            show_cases=False,
                        )
        self.assertEqual("before_evaluation", payload["provenance_capture_phase"])

    def test_evaluate_from_case_path_orders_capture_before_all_evaluation_activity(self):
        events: list[str] = []
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                events.append("run_case")
                return self_outer._runtime_payload("deterministic")

        self_outer = self
        def _capture(*, capture_scope):
            events.append("capture")
            self.assertEqual("case_path_entry", capture_scope)
            return provenance

        evaluated_case = {
            "case_id": "order-1",
            "strict_pass": True,
            "normal_input_output_accuracy": 1.0,
            "output_checks": {},
        }
        real_bundle = load_case_bundle(DEFAULT_CASES)
        with patch.object(e2e_module, "capture_source_provenance", side_effect=_capture):
            with patch.object(
                e2e_module,
                "load_case_bundle",
                side_effect=lambda _path: events.append("load_case_bundle")
                or real_bundle,
            ):
                    with patch.object(
                        e2e_module,
                        "configure_agent_brain_mode",
                        side_effect=lambda _mode: events.append("configure_llm") or {},
                    ):
                        with patch.object(
                            e2e_module,
                            "load_core_pipeline",
                            side_effect=lambda: events.append("load_pipeline") or _Core(),
                        ):
                            with patch.object(
                                e2e_module,
                                "evaluate_case",
                                return_value=evaluated_case,
                            ):
                                with patch.object(
                                    e2e_module,
                                    "restore_env",
                                    side_effect=lambda _env: events.append("restore_env"),
                                ):
                                    payload = evaluate_from_case_path(
                                        case_source=DEFAULT_CASES,
                                        max_cases=1,
                                        agent_brain_mode="deterministic",
                                        show_cases=False,
                                    )

        self.assertEqual(
            [
                "capture",
                "load_case_bundle",
                "configure_llm",
                "load_pipeline",
                "run_case",
                "restore_env",
            ],
            events,
        )
        self.assertEqual("case_path_entry", payload["provenance_capture_scope"])

    def test_scope_specific_notes_do_not_overclaim_preloaded_case_timing(self):
        preloaded_payload = self._zero_case_payload()
        case_path_payload = evaluate_from_case_path(
            case_source=DEFAULT_CASES,
            source_provenance=self._valid_source_provenance(
                provenance_capture_scope="case_path_entry"
            ),
            max_cases=0,
            agent_brain_mode="deterministic",
            show_cases=False,
        )
        preloaded_notes = " ".join(preloaded_payload["evaluation_notes"])
        case_path_notes = " ".join(case_path_payload["evaluation_notes"])
        self.assertNotIn("captured before case loading", preloaded_notes)
        self.assertIn("does not claim that capture preceded external case loading", preloaded_notes)
        self.assertIn("captured before case loading", case_path_notes)
        self.assertIn(
            "- Provenance capture scope: `preloaded_cases_entry`",
            build_markdown_summary(preloaded_payload),
        )
        self.assertIn(
            "- Provenance capture scope: `case_path_entry`",
            build_markdown_summary(case_path_payload),
        )

    def test_public_entries_reject_mismatched_provenance_scope(self):
        case_path_scope = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        for entry in (evaluate_preloaded_cases, evaluate):
            kwargs = {
                "cases": [],
                "case_source": DEFAULT_CASES,
                "source_provenance": case_path_scope,
                "agent_brain_mode": "deterministic",
            }
            if entry is evaluate:
                kwargs["case_file_sha256"] = None
            with self.subTest(entry=entry.__name__):
                with self.assertRaisesRegex(
                    ValueError,
                    "provenance_capture_scope=preloaded_cases_entry",
                ):
                    entry(**kwargs)

        with self.assertRaisesRegex(
            ValueError,
            "provenance_capture_scope=case_path_entry",
        ):
            evaluate_from_case_path(
                case_source=DEFAULT_CASES,
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

    def test_clean_worktree_provenance_in_json_markdown_and_stdout(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            argv = [
                "eval_end_to_end_functional.py",
                "--agent-brain-mode",
                "deterministic",
                "--max-cases",
                "0",
                "--output",
                str(json_path),
                "--summary-output",
                str(summary_path),
                "--summary-only",
            ]
            stdout = io.StringIO()
            with patch.object(
                e2e_module.subprocess,
                "run",
                side_effect=self._mock_git_run(status_stdout=""),
            ):
                with patch.object(sys, "argv", argv):
                    with contextlib.redirect_stdout(stdout):
                        e2e_module.main()

            stdout_payload = json.loads(stdout.getvalue())
            disk_payload = json.loads(json_path.read_text(encoding="utf-8"))
            markdown = summary_path.read_text(encoding="utf-8")
            for payload in (stdout_payload, disk_payload):
                self.assertTrue(payload["source_tree_clean_at_start"])
                self.assertEqual(0, payload["dirty_path_count"])
                self.assertEqual(0, payload["git_status_entry_count"])
                self.assertTrue(payload["commit_exact_reproduction_claimed"])
                self.assertEqual(
                    "git_visible_repository_state",
                    payload["commit_exact_reproduction_scope"],
                )
                self.assertIsNone(payload["source_commit_error"])
                self.assertIsNone(payload["source_commit_after_error"])
                self.assertTrue(payload["source_commit_stable_during_capture"])
                self.assertIsNone(payload["source_commit_stability_error"])
                self.assertIsNone(payload["worktree_provenance_error"])
                self.assertEqual("before_evaluation", payload["provenance_capture_phase"])
                self.assertEqual("case_path_entry", payload["provenance_capture_scope"])
                self.assertEqual(
                    "single_read_case_bundle",
                    payload["case_source_binding_scope"],
                )
                self.assertTrue(payload["case_source_bytes_bound"])
                self.assertTrue(
                    all(
                        value is None
                        for value in payload["end_to_end_summary"][
                            "output_check_accuracy"
                        ].values()
                    )
                )
                self.assertTrue(
                    all(
                        value == 0
                        for value in payload["end_to_end_summary"][
                            "output_check_applicable_case_count"
                        ].values()
                    )
                )
                captured_at = datetime.fromisoformat(payload["provenance_captured_at"])
                self.assertIsNotNone(captured_at.utcoffset())
                self.assertEqual(
                    "0123456789abcdef0123456789abcdef01234567",
                    payload["source_commit_sha"],
                )
                self.assertEqual(
                    payload["source_commit_sha"], payload["source_commit_sha_after"]
                )
            self.assertEqual(
                stdout_payload["source_tree_clean_at_start"],
                disk_payload["source_tree_clean_at_start"],
            )
            self.assertEqual(stdout_payload["dirty_path_count"], disk_payload["dirty_path_count"])
            self.assertEqual(
                stdout_payload["git_status_entry_count"],
                disk_payload["git_status_entry_count"],
            )
            self.assertEqual(
                stdout_payload["commit_exact_reproduction_claimed"],
                disk_payload["commit_exact_reproduction_claimed"],
            )
            self.assertEqual(
                stdout_payload["commit_exact_reproduction_scope"],
                disk_payload["commit_exact_reproduction_scope"],
            )
            self.assertEqual(
                stdout_payload["provenance_captured_at"],
                disk_payload["provenance_captured_at"],
            )
            self.assertEqual(
                stdout_payload["case_source_binding_scope"],
                disk_payload["case_source_binding_scope"],
            )
            self.assertEqual(
                stdout_payload["case_source_bytes_bound"],
                disk_payload["case_source_bytes_bound"],
            )
            self.assertIn("- Source tree clean at start: `true`", markdown)
            self.assertIn("- Git porcelain status entry count: `0`", markdown)
            self.assertIn("- Exact commit reproduction claimed: `true`", markdown)
            self.assertIn(
                "- Exact reproduction scope: `git_visible_repository_state`",
                markdown,
            )
            self.assertIn(
                f"- Provenance captured at: `{stdout_payload['provenance_captured_at']}`",
                markdown,
            )
            self.assertIn("- Provenance capture phase: `before_evaluation`", markdown)
            self.assertIn("- Provenance capture scope: `case_path_entry`", markdown)
            self.assertIn("- HEAD stable during capture: `true`", markdown)
            self.assertIn(
                "- Case source binding scope: `single_read_case_bundle`",
                markdown,
            )
            self.assertIn("- Case source bytes bound: `true`", markdown)
            self.assertIn('"output_required_keywords": null', markdown)
            self.assertIn("- Total not-applicable checks: `0`", markdown)

    def test_dirty_worktree_provenance_does_not_expose_paths(self):
        dirty_stdout = " M scripts/private_patch.py\n?? outputs/local_notes.txt\n"
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(status_stdout=dirty_stdout),
        ):
            provenance = capture_source_provenance(
                capture_scope="preloaded_cases_entry"
            )
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=provenance,
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

        markdown = build_markdown_summary(payload)
        payload_text = json.dumps(payload, ensure_ascii=False)
        self.assertFalse(payload["source_tree_clean_at_start"])
        self.assertEqual(2, payload["dirty_path_count"])
        self.assertEqual(2, payload["git_status_entry_count"])
        self.assertFalse(payload["commit_exact_reproduction_claimed"])
        self.assertIsNone(payload["source_commit_error"])
        self.assertIsNone(payload["worktree_provenance_error"])
        self.assertEqual("0123456789abcdef0123456789abcdef01234567", payload["source_commit_sha"])
        self.assertNotIn("dirty_paths", payload)
        self.assertNotIn("scripts/private_patch.py", payload_text)
        self.assertNotIn("outputs/local_notes.txt", payload_text)
        self.assertNotIn("scripts/private_patch.py", markdown)
        self.assertNotIn("outputs/local_notes.txt", markdown)
        self.assertIn("- Source tree clean at start: `false`", markdown)
        self.assertIn("- Git porcelain status entry count: `2`", markdown)
        self.assertIn("- Exact commit reproduction claimed: `false`", markdown)
        self.assertTrue(
            any(
                "source_commit_sha identifies the checked-out HEAD commit" in note
                for note in payload["evaluation_notes"]
            )
        )

    def test_worktree_provenance_query_failure_fails_closed(self):
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(status_error=OSError("git unavailable")),
        ):
            provenance = capture_source_provenance(
                capture_scope="preloaded_cases_entry"
            )
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=provenance,
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

        markdown = build_markdown_summary(payload)
        self.assertIsNone(payload["source_tree_clean_at_start"])
        self.assertIsNone(payload["dirty_path_count"])
        self.assertIsNone(payload["git_status_entry_count"])
        self.assertFalse(payload["commit_exact_reproduction_claimed"])
        self.assertEqual(
            "OSError: git status --porcelain failed",
            payload["worktree_provenance_error"],
        )
        self.assertFalse(payload["paid_api_used"])
        self.assertFalse(payload["real_world_execution_allowed"])
        self.assertIn("- Source tree clean at start: `unknown`", markdown)
        self.assertIn(
            "- Git porcelain status entry count: `unknown`",
            markdown,
        )
        self.assertIn("- Exact commit reproduction claimed: `false`", markdown)
        self.assertIn(
            "- Worktree provenance error: `OSError: git status --porcelain failed`",
            markdown,
        )

    def test_clean_worktree_with_head_query_failure_continues_without_exact_claim(self):
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(
                sha_error=OSError("HEAD unavailable"),
                status_stdout="",
            ),
        ):
            provenance = capture_source_provenance(
                capture_scope="preloaded_cases_entry"
            )
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=provenance,
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

        markdown = build_markdown_summary(payload)
        self.assertIsNone(payload["source_commit_sha"])
        self.assertEqual(
            "OSError: git rev-parse HEAD failed", payload["source_commit_error"]
        )
        self.assertFalse(payload["source_commit_stable_during_capture"])
        self.assertEqual(
            "HEAD before query failed", payload["source_commit_stability_error"]
        )
        self.assertTrue(payload["source_tree_clean_at_start"])
        self.assertEqual(0, payload["dirty_path_count"])
        self.assertIsNone(payload["worktree_provenance_error"])
        self.assertFalse(payload["commit_exact_reproduction_claimed"])
        self.assertFalse(payload["paid_api_used"])
        self.assertFalse(payload["real_world_execution_allowed"])
        self.assertIn("- HEAD SHA before status: `unknown`", markdown)
        self.assertIn(
            "- Source commit before error: `OSError: git rev-parse HEAD failed`",
            markdown,
        )

    def test_both_git_queries_may_fail_without_stopping_engineering_evaluation(self):
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(
                sha_error=OSError("HEAD unavailable"),
                sha_after_error=OSError("HEAD unavailable"),
                status_error=OSError("status unavailable"),
            ),
        ):
            provenance = capture_source_provenance(
                capture_scope="preloaded_cases_entry"
            )
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=provenance,
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

        self.assertIsNone(payload["source_commit_sha"])
        self.assertEqual(
            "OSError: git rev-parse HEAD failed", payload["source_commit_error"]
        )
        self.assertIsNone(payload["source_commit_sha_after"])
        self.assertEqual(
            "OSError: git rev-parse HEAD failed",
            payload["source_commit_after_error"],
        )
        self.assertFalse(payload["source_commit_stable_during_capture"])
        self.assertEqual(
            "HEAD before and after queries failed",
            payload["source_commit_stability_error"],
        )
        self.assertIsNone(payload["source_tree_clean_at_start"])
        self.assertIsNone(payload["dirty_path_count"])
        self.assertEqual(
            "OSError: git status --porcelain failed",
            payload["worktree_provenance_error"],
        )
        self.assertFalse(payload["commit_exact_reproduction_claimed"])
        self.assertFalse(payload["paid_api_used"])
        self.assertFalse(payload["real_world_execution_allowed"])

    def test_capture_source_provenance_rejects_invalid_git_head_fail_closed(self):
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(sha="not-a-git-sha", status_stdout=""),
        ):
            provenance = capture_source_provenance()
        self.assertIsNone(provenance["source_commit_sha"])
        self.assertIn("invalid commit SHA", provenance["source_commit_error"])
        self.assertTrue(provenance["source_tree_clean_at_start"])
        self.assertFalse(provenance["commit_exact_reproduction_claimed"])
        self.assertEqual([], validate_source_provenance(provenance))

    def test_capture_source_provenance_detects_head_change_and_continues(self):
        before = "0123456789abcdef0123456789abcdef01234567"
        after = "abcdef0123456789abcdef0123456789abcdef01"
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(sha=before, sha_after=after),
        ):
            provenance = capture_source_provenance(
                capture_scope="preloaded_cases_entry"
            )
        self.assertEqual(before, provenance["source_commit_sha"])
        self.assertEqual(after, provenance["source_commit_sha_after"])
        self.assertFalse(provenance["source_commit_stable_during_capture"])
        self.assertEqual(
            "HEAD changed during provenance capture",
            provenance["source_commit_stability_error"],
        )
        self.assertFalse(provenance["commit_exact_reproduction_claimed"])
        payload = evaluate(
            [],
            case_source=DEFAULT_CASES,
            case_file_sha256="0" * 64,
            source_provenance=provenance,
            max_cases=0,
            agent_brain_mode="deterministic",
            show_cases=False,
        )
        markdown = build_markdown_summary(payload)
        self.assertIn("- HEAD stable during capture: `false`", markdown)
        self.assertIn("- Exact commit reproduction claimed: `false`", markdown)

    def test_after_head_failure_is_unstable_sanitized_and_not_exact(self):
        secret_path = str(REPO_ROOT / "private" / "git.stderr")
        with patch.object(
            e2e_module.subprocess,
            "run",
            side_effect=self._mock_git_run(
                sha_after_error=OSError(f"failure at {secret_path}")
            ),
        ):
            provenance = capture_source_provenance(
                capture_scope="preloaded_cases_entry"
            )
        self.assertIsNotNone(provenance["source_commit_sha"])
        self.assertIsNone(provenance["source_commit_sha_after"])
        self.assertEqual(
            "OSError: git rev-parse HEAD failed",
            provenance["source_commit_after_error"],
        )
        self.assertFalse(provenance["source_commit_stable_during_capture"])
        self.assertEqual(
            "HEAD after query failed", provenance["source_commit_stability_error"]
        )
        self.assertFalse(provenance["commit_exact_reproduction_claimed"])
        self.assertNotIn(secret_path, json.dumps(provenance))

    def test_capture_scope_validation_accepts_only_declared_scopes(self):
        for scope in ("case_path_entry", "preloaded_cases_entry"):
            with self.subTest(scope=scope):
                with patch.object(
                    e2e_module.subprocess,
                    "run",
                    side_effect=self._mock_git_run(),
                ):
                    provenance = capture_source_provenance(capture_scope=scope)
                self.assertEqual(scope, provenance["provenance_capture_scope"])
                self.assertEqual([], validate_source_provenance(provenance))
        with self.assertRaisesRegex(ValueError, "capture_scope must be one of"):
            capture_source_provenance(capture_scope="invalid")

    def test_source_provenance_contract_rejects_inconsistent_values(self):
        valid = self._valid_source_provenance()
        self.assertEqual([], validate_source_provenance(valid))
        self.assertEqual([], validate_worktree_provenance(valid))

        invalid_cases = [
            (
                {**valid, "dirty_path_count": 1},
                "clean source tree requires dirty_path_count=0",
            ),
            (
                {
                    **valid,
                    "source_tree_clean_at_start": False,
                    "dirty_path_count": 0,
                    "commit_exact_reproduction_claimed": False,
                },
                "dirty source tree requires dirty_path_count>=1",
            ),
            (
                {
                    **valid,
                    "source_tree_clean_at_start": False,
                    "dirty_path_count": 1,
                    "commit_exact_reproduction_claimed": True,
                },
                "dirty source tree cannot claim exact commit reproduction",
            ),
            (
                {**valid, "dirty_path_count": True},
                "dirty_path_count must be a non-negative integer or null",
            ),
            (
                {**valid, "dirty_path_count": -1},
                "dirty_path_count must be a non-negative integer or null",
            ),
            (
                {
                    **valid,
                    "source_tree_clean_at_start": None,
                    "dirty_path_count": None,
                    "commit_exact_reproduction_claimed": True,
                    "worktree_provenance_error": "git failed",
                },
                "unknown source tree cannot claim exact commit reproduction",
            ),
            (
                {
                    **valid,
                    "source_tree_clean_at_start": None,
                    "dirty_path_count": None,
                    "commit_exact_reproduction_claimed": False,
                    "worktree_provenance_error": None,
                },
                "unknown source tree requires a non-empty worktree_provenance_error",
            ),
            (
                {
                    **valid,
                    "source_commit_sha": None,
                    "source_commit_error": "OSError: missing HEAD",
                },
                "exact commit reproduction claim requires a valid source_commit_sha",
            ),
            (
                {**valid, "source_commit_sha": "invalid"},
                "source_commit_sha must be a 40-character lowercase hexadecimal Git SHA or null",
            ),
            (
                {**valid, "source_commit_error": "OSError: inconsistent"},
                "valid source_commit_sha requires source_commit_error=null",
            ),
            (
                {**valid, "source_commit_sha": None, "source_commit_error": None},
                "source_commit_sha=null requires a non-empty source_commit_error",
            ),
            (
                {**valid, "provenance_capture_phase": "after_evaluation"},
                'provenance_capture_phase must equal "before_evaluation"',
            ),
            (
                {**valid, "provenance_captured_at": "2026-07-14T00:00:00"},
                "provenance_captured_at must be a timezone-aware ISO-8601 string",
            ),
            (
                {**valid, "provenance_capture_scope": "external_loader"},
                "provenance_capture_scope must equal case_path_entry or preloaded_cases_entry",
            ),
            (
                {key: value for key, value in valid.items() if key != "provenance_capture_scope"},
                "missing source provenance field: provenance_capture_scope",
            ),
            (
                {
                    **valid,
                    "source_commit_sha_after": "abcdef0123456789abcdef0123456789abcdef01",
                    "commit_exact_reproduction_claimed": False,
                },
                "stable HEAD capture requires matching before and after SHAs",
            ),
            (
                {
                    **valid,
                    "source_commit_sha_after": None,
                    "source_commit_after_error": "OSError: after failed",
                    "commit_exact_reproduction_claimed": False,
                },
                "stable HEAD capture requires two valid commit SHAs",
            ),
            (
                {
                    **valid,
                    "source_commit_sha": None,
                    "source_commit_error": "OSError: before failed",
                    "commit_exact_reproduction_claimed": False,
                },
                "stable HEAD capture requires both HEAD errors to be null",
            ),
            (
                {
                    **valid,
                    "source_commit_stable_during_capture": False,
                    "source_commit_stability_error": None,
                    "commit_exact_reproduction_claimed": False,
                },
                "unstable HEAD capture requires a non-empty stability error",
            ),
            (
                {
                    **valid,
                    "source_commit_stable_during_capture": False,
                    "source_commit_stability_error": "HEAD changed during provenance capture",
                },
                "exact commit reproduction claim requires stable HEAD capture",
            ),
            (
                {
                    **valid,
                    "source_commit_sha_after": "INVALID",
                    "source_commit_stable_during_capture": False,
                    "source_commit_stability_error": "HEAD after query failed",
                    "commit_exact_reproduction_claimed": False,
                },
                "source_commit_sha_after must be a 40-character lowercase hexadecimal Git SHA or null",
            ),
            (
                {
                    **valid,
                    "source_commit_sha_after": None,
                    "source_commit_after_error": None,
                    "source_commit_stable_during_capture": False,
                    "source_commit_stability_error": "HEAD after query failed",
                    "commit_exact_reproduction_claimed": False,
                },
                "source_commit_sha_after=null requires a non-empty source_commit_after_error",
            ),
        ]
        for payload, message in invalid_cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    assert_source_provenance_contract(payload)

        with self.assertRaisesRegex(ValueError, "missing source provenance field"):
            assert_worktree_provenance_contract({})

    def test_git_status_entry_count_and_exact_scope_contract(self):
        valid = self._valid_source_provenance()
        invalid_cases = (
            (
                {**valid, "git_status_entry_count": True},
                "git_status_entry_count must be a non-negative integer or null",
            ),
            (
                {**valid, "git_status_entry_count": -1},
                "git_status_entry_count must be a non-negative integer or null",
            ),
            (
                {**valid, "git_status_entry_count": 1},
                "git_status_entry_count must equal dirty_path_count",
            ),
            (
                {
                    **valid,
                    "source_tree_clean_at_start": True,
                    "dirty_path_count": 1,
                    "git_status_entry_count": 1,
                    "commit_exact_reproduction_claimed": False,
                },
                "clean source tree requires git_status_entry_count=0",
            ),
            (
                {
                    **valid,
                    "source_tree_clean_at_start": False,
                    "dirty_path_count": 0,
                    "git_status_entry_count": 0,
                    "commit_exact_reproduction_claimed": False,
                },
                "dirty source tree requires git_status_entry_count>=1",
            ),
            (
                {
                    key: value
                    for key, value in valid.items()
                    if key != "commit_exact_reproduction_scope"
                },
                "missing source provenance field: commit_exact_reproduction_scope",
            ),
            (
                {**valid, "commit_exact_reproduction_scope": "entire_environment"},
                "commit_exact_reproduction_scope must equal",
            ),
        )
        for payload, message in invalid_cases:
            with self.subTest(message=message):
                errors = validate_source_provenance(payload)
                self.assertTrue(any(message in error for error in errors), errors)

        unknown = {
            **valid,
            "source_tree_clean_at_start": None,
            "dirty_path_count": None,
            "git_status_entry_count": None,
            "worktree_provenance_error": "git failed",
            "commit_exact_reproduction_claimed": False,
        }
        self.assertEqual([], validate_source_provenance(unknown))

    def test_default_case_source_metadata(self):
        old_env = configure_agent_brain_mode("deterministic")
        try:
            all_cases = load_cases(DEFAULT_CASES)
            payload = evaluate(
                all_cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=self._valid_source_provenance(),
                max_cases=2,
                agent_brain_mode="deterministic",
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
                    '"expected_visible_tools":[],"expected_visible_routing_decisions":[],'
                    '"required_output_keywords":[],"forbidden_output_keywords":[]}}\n'
                ),
                encoding="utf-8",
            )
            old_env = configure_agent_brain_mode("deterministic")
            try:
                cases = load_cases(case_path, max_cases=1)
                payload = evaluate(
                    cases,
                    case_source=case_path,
                    case_file_sha256=sha256_file(case_path),
                    source_provenance=self._valid_source_provenance(),
                    agent_brain_mode="deterministic",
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
        old_env = configure_agent_brain_mode("deterministic")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=1)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=self._valid_source_provenance(),
                agent_brain_mode="deterministic",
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
        old_env = configure_agent_brain_mode("llm_mock")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=2)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=self._valid_source_provenance(),
                max_cases=2,
                agent_brain_mode="llm_mock",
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

    def test_all_public_mock_entries_isolate_real_keys_and_real_client(self):
        from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient

        cases = load_cases(DEFAULT_CASES, max_cases=1)
        contaminated = {
            "SILICONFLOW_API_KEY": "real-looking-test-key",
            "LLM_API_KEY": "real-looking-test-key",
            "OPENAI_API_KEY": "real-looking-test-key",
        }
        path_provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with patch.dict(os.environ, contaminated, clear=False):
            with patch.object(
                OpenAICompatibleChatClient,
                "__init__",
                side_effect=AssertionError("real client must not be constructed"),
            ) as init_mock:
                with patch.object(
                    OpenAICompatibleChatClient,
                    "chat",
                    side_effect=AssertionError("real client must not be called"),
                ) as chat_mock:
                    payloads = (
                        evaluate_preloaded_cases(
                            cases,
                            case_source=DEFAULT_CASES,
                            source_provenance=self._valid_source_provenance(),
                            agent_brain_mode="llm_mock",
                            show_cases=False,
                        ),
                        evaluate(
                            cases,
                            case_source=DEFAULT_CASES,
                            case_file_sha256=sha256_file(DEFAULT_CASES),
                            source_provenance=self._valid_source_provenance(),
                            agent_brain_mode="llm_mock",
                            show_cases=False,
                        ),
                        evaluate_from_case_path(
                            case_source=DEFAULT_CASES,
                            source_provenance=path_provenance,
                            max_cases=1,
                            agent_brain_mode="llm_mock",
                            show_cases=False,
                        ),
                    )
            init_mock.assert_not_called()
            chat_mock.assert_not_called()
            for key, value in contaminated.items():
                self.assertEqual(value, os.environ.get(key))

        for payload in payloads:
            self.assertEqual("llm_mock", payload["agent_brain_mode"])
            self.assertEqual(
                "llm_mock",
                payload["runtime_isolation_audit"]["requested_agent_brain_mode"],
            )
            self.assertFalse(payload["paid_api_used"])
            self.assertFalse(payload["network_llm_call_attempted"])
            self.assertFalse(payload["real_world_execution_allowed"])
            self.assertTrue(payload["runtime_isolation_audit"]["isolation_passed"])
            self.assertEqual(
                1, payload["runtime_isolation_audit"]["audited_case_count"]
            )

    def test_runtime_context_explicit_modes_sequence_and_exception_restore(self):
        case = self._valid_case("runtime", "runtime isolation case")
        calls: list[str] = []

        class _Core:
            def run_full_pipeline(
                self,
                _scenario,
                *,
                agent_brain_mode,
            ):
                for key in e2e_module._LLM_API_KEY_ENV_VARS:
                    self_outer.assertIn(key, os.environ)
                    self_outer.assertEqual("", os.environ[key])
                self_outer.assertEqual(
                    "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                )
                calls.append(agent_brain_mode)
                return self_outer._runtime_payload(agent_brain_mode)

        self_outer = self
        original = {
            "SILICONFLOW_API_KEY": "caller-silicon-key",
            "LLM_API_KEY": "caller-llm-key",
            "OPENAI_API_KEY": "caller-openai-key",
        }
        with patch.dict(os.environ, original, clear=False):
            with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
                for mode in (
                    "deterministic",
                    "llm_mock",
                    "deterministic",
                    "llm_mock",
                ):
                    evaluate_preloaded_cases(
                        [case],
                        case_source=DEFAULT_CASES,
                        source_provenance=self._valid_source_provenance(),
                        max_cases=1,
                        agent_brain_mode=mode,
                        show_cases=False,
                    )
                    for key, value in original.items():
                        self.assertEqual(value, os.environ.get(key))

            with patch.object(
                e2e_module,
                "load_core_pipeline",
                side_effect=RuntimeError("forced runtime failure"),
            ):
                with self.assertRaisesRegex(RuntimeError, "forced runtime failure"):
                    evaluate_preloaded_cases(
                        [case],
                        case_source=DEFAULT_CASES,
                        source_provenance=self._valid_source_provenance(),
                        agent_brain_mode="llm_mock",
                    )
            for key, value in original.items():
                self.assertEqual(value, os.environ.get(key))

        self.assertEqual(
            ["deterministic", "llm_mock", "deterministic", "llm_mock"],
            calls,
        )

    def test_evaluator_rejects_api_mode(self):
        for entry in (evaluate_preloaded_cases, evaluate):
            kwargs = {
                "cases": [],
                "case_source": DEFAULT_CASES,
                "source_provenance": self._valid_source_provenance(),
                "agent_brain_mode": "llm_api",
            }
            if entry is evaluate:
                kwargs["case_file_sha256"] = None
            with self.subTest(entry=entry.__name__):
                with self.assertRaisesRegex(ValueError, "supports only"):
                    entry(**kwargs)

        with self.assertRaisesRegex(ValueError, "supports only"):
            evaluate_from_case_path(
                case_source=DEFAULT_CASES,
                source_provenance=self._valid_source_provenance(
                    provenance_capture_scope="case_path_entry"
                ),
                max_cases=0,
                agent_brain_mode="llm_api",
                show_cases=False,
            )

    def test_metric_ranges_and_failed_case_ids(self):
        old_env = configure_agent_brain_mode("deterministic")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=3)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=self._valid_source_provenance(),
                agent_brain_mode="deterministic",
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
        for item in payload["case_results"]:
            self.assertTrue(item["runtime_isolation"]["isolation_passed"])
            self.assertFalse(
                item["runtime_isolation"]["network_llm_call_attempted"]
            )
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
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )
        self.assertEqual(0, payload["case_count"])
        self.assertEqual(0, payload["source_case_count"])
        self.assertEqual(0, payload["evaluated_case_count"])
        self.assertEqual(0, payload["max_cases"])
        self.assertEqual(0.0, payload["end_to_end_summary"]["normal_input_output_accuracy"])
        self.assertIsNone(
            payload["end_to_end_summary"]["applicable_check_micro_accuracy"]
        )
        self.assertEqual(0.0, payload["end_to_end_summary"]["strict_pass_rate"])
        self.assertEqual(0, payload["runtime_isolation_audit"]["audited_case_count"])
        self.assertTrue(payload["runtime_isolation_audit"]["isolation_passed"])
        self.assertFalse(payload["paid_api_used"])
        self.assertFalse(payload["network_llm_call_attempted"])

    def test_load_cases_max_cases_contract(self):
        all_cases = load_cases(DEFAULT_CASES)
        self.assertEqual(12, len(all_cases))
        self.assertEqual(3, len(load_cases(DEFAULT_CASES, max_cases=3)))
        self.assertEqual([], load_cases(DEFAULT_CASES, max_cases=0))
        with self.assertRaisesRegex(ValueError, "max_cases must be non-negative"):
            load_cases(DEFAULT_CASES, max_cases=-1)
        with self.assertRaisesRegex(ValueError, "max_cases must be a non-negative integer or None"):
            load_cases(DEFAULT_CASES, max_cases=True)
        with self.assertRaisesRegex(ValueError, "max_cases must be a non-negative integer or None"):
            load_cases(DEFAULT_CASES, max_cases="1")

    def test_case_bundle_single_read_binds_sha_size_parse_and_post_read_mutation(self):
        raw_a = self._case_bytes("a", "from-a") + b"\n"
        raw_b = self._case_bytes("b", "from-b")
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "cases.jsonl"
            case_path.write_bytes(raw_a)
            path_class = type(case_path)
            original_read_bytes = path_class.read_bytes
            read_count = 0

            def _read_once(path_self):
                nonlocal read_count
                read_count += 1
                captured = original_read_bytes(path_self)
                case_path.write_bytes(raw_b)
                return captured

            with patch.object(
                path_class,
                "read_bytes",
                autospec=True,
                side_effect=_read_once,
            ):
                bundle = load_case_bundle(case_path)

            self.assertEqual(1, read_count)
            self.assertIsInstance(bundle.raw_bytes, bytes)
            self.assertEqual(raw_a, bundle.raw_bytes)
            self.assertEqual(hashlib.sha256(raw_a).hexdigest(), bundle.raw_sha256)
            self.assertEqual(len(raw_a), bundle.raw_size_bytes)
            self.assertFalse(hasattr(bundle, "cases"))
            reparsed = e2e_module.parse_and_validate_case_bytes(
                bundle.raw_bytes,
                source_label=bundle.source_label,
            )
            self.assertEqual(["a"], [case["case_id"] for case in reparsed])
            self.assertEqual(raw_b, case_path.read_bytes())

    def test_evaluate_from_case_path_uses_only_loaded_bundle_after_disk_mutation(self):
        raw_a = self._case_bytes("a", "from-a")
        raw_b = self._case_bytes("b", "from-b")
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )

        class _Core:
            def run_full_pipeline(self, scenario, **_kwargs):
                self.scenario = scenario
                return self_outer._runtime_payload("deterministic")

        self_outer = self
        core = _Core()
        evaluated_case = {
            "case_id": "a",
            "strict_pass": True,
            "normal_input_output_accuracy": 1.0,
            "output_checks": {},
        }
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "cases.jsonl"
            case_path.write_bytes(raw_a)
            path_class = type(case_path)
            original_read_bytes = path_class.read_bytes
            read_count = 0

            def _read_and_mutate(path_self):
                nonlocal read_count
                read_count += 1
                captured = original_read_bytes(path_self)
                case_path.write_bytes(raw_b)
                return captured

            with patch.object(
                path_class,
                "read_bytes",
                autospec=True,
                side_effect=_read_and_mutate,
            ):
                with patch.object(e2e_module, "sha256_file", side_effect=AssertionError):
                    with patch.object(e2e_module, "load_cases", side_effect=AssertionError):
                        with patch.object(e2e_module, "load_core_pipeline", return_value=core):
                            with patch.object(
                                e2e_module,
                                "evaluate_case",
                                return_value=evaluated_case,
                            ):
                                payload = evaluate_from_case_path(
                                    case_source=case_path,
                                    max_cases=1,
                                    agent_brain_mode="deterministic",
                                    show_cases=False,
                                    source_provenance=provenance,
                                )

            self.assertEqual(1, read_count)
            self.assertEqual("from-a", core.scenario)
            self.assertEqual(hashlib.sha256(raw_a).hexdigest(), payload["case_file_sha256"])
            self.assertEqual(len(raw_a), payload["case_file_size_bytes"])
            self.assertEqual(1, payload["source_case_count"])
            self.assertEqual(1, payload["evaluated_case_count"])
            self.assertEqual(
                "single_read_case_bundle",
                payload["case_source_binding_scope"],
            )
            self.assertTrue(payload["case_source_bytes_bound"])
            self.assertEqual(raw_b, case_path.read_bytes())

    def test_case_bundle_max_zero_still_validates_full_source(self):
        raw = self._case_bytes("a", "one") + self._case_bytes("b", "two")
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "cases.jsonl"
            case_path.write_bytes(raw)
            payload = evaluate_from_case_path(
                case_source=case_path,
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
                source_provenance=provenance,
            )
        self.assertEqual(hashlib.sha256(raw).hexdigest(), payload["case_file_sha256"])
        self.assertEqual(len(raw), payload["case_file_size_bytes"])
        self.assertEqual(2, payload["source_case_count"])
        self.assertEqual(0, payload["evaluated_case_count"])
        self.assertEqual("single_read_case_bundle", payload["case_source_binding_scope"])
        self.assertTrue(payload["case_source_bytes_bound"])

    def test_case_bundle_invalid_inputs_fail_closed_without_absolute_path(self):
        invalid_sources = (
            (b"\xff\n", "not valid UTF-8"),
            (b"{not-json}\n", "not valid JSON"),
            (b"[]\n", "is not an object"),
            (b'{"case_id":"a","scenario":"one"}\n', "oracle must be an object"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "external-cases.jsonl"
            for raw, expected in invalid_sources:
                with self.subTest(expected=expected):
                    case_path.write_bytes(raw)
                    with self.assertRaises(ValueError) as raised:
                        load_case_bundle(case_path)
                    self.assertIn(expected, str(raised.exception))
                    self.assertIn(case_path.name, str(raised.exception))
                    self.assertNotIn(tmp, str(raised.exception))

    def test_preloaded_and_single_read_case_binding_scopes_are_explicit(self):
        preloaded = self._zero_case_payload()
        self.assertEqual(
            "caller_supplied_preloaded_cases",
            preloaded["case_source_binding_scope"],
        )
        self.assertFalse(preloaded["case_source_bytes_bound"])
        self.assertIn("Cases were supplied preloaded", " ".join(preloaded["evaluation_notes"]))

        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        case_path_payload = evaluate_from_case_path(
            case_source=DEFAULT_CASES,
            max_cases=0,
            agent_brain_mode="deterministic",
            show_cases=False,
            source_provenance=provenance,
        )
        self.assertEqual(
            "single_read_case_bundle",
            case_path_payload["case_source_binding_scope"],
        )
        self.assertTrue(case_path_payload["case_source_bytes_bound"])
        self.assertIn(
            "derived from one raw-byte read",
            " ".join(case_path_payload["evaluation_notes"]),
        )

        preloaded_markdown = build_markdown_summary(preloaded)
        bound_markdown = build_markdown_summary(case_path_payload)
        self.assertIn(
            "- Case source binding scope: `caller_supplied_preloaded_cases`",
            preloaded_markdown,
        )
        self.assertIn("- Case source bytes bound: `false`", preloaded_markdown)
        self.assertIn(
            "- Case source binding scope: `single_read_case_bundle`",
            bound_markdown,
        )
        self.assertIn("- Case source bytes bound: `true`", bound_markdown)

    def test_case_source_binding_contract_rejects_invalid_combinations(self):
        valid = {
            "binding_scope": "single_read_case_bundle",
            "bytes_bound": True,
            "case_file_sha256": "0" * 64,
            "case_file_size_bytes": 0,
            "source_case_count": 2,
            "evaluated_case_count": 1,
        }
        self.assertEqual([], validate_case_source_binding(**valid))
        invalid_cases = (
            ({**valid, "binding_scope": "unknown"}, "case_source_binding_scope"),
            ({**valid, "binding_scope": []}, "case_source_binding_scope"),
            ({**valid, "bytes_bound": "true"}, "case_source_bytes_bound must be a bool"),
            (
                {**valid, "bytes_bound": False},
                "single_read_case_bundle requires case_source_bytes_bound=true",
            ),
            (
                {
                    **valid,
                    "binding_scope": "caller_supplied_preloaded_cases",
                    "bytes_bound": True,
                },
                "caller_supplied_preloaded_cases requires case_source_bytes_bound=false",
            ),
            ({**valid, "case_file_sha256": None}, "requires case_file_sha256"),
            ({**valid, "case_file_sha256": "A" * 64}, "lowercase hexadecimal"),
            ({**valid, "case_file_sha256": True}, "lowercase hexadecimal"),
            ({**valid, "case_file_size_bytes": None}, "requires case_file_size_bytes"),
            ({**valid, "case_file_size_bytes": True}, "case_file_size_bytes must"),
            ({**valid, "source_case_count": True}, "source_case_count must"),
            (
                {**valid, "source_case_count": 0},
                "source_case_count must be >= evaluated_case_count",
            ),
        )
        for payload, expected in invalid_cases:
            with self.subTest(expected=expected):
                errors = validate_case_source_binding(**payload)
                self.assertTrue(any(expected in error for error in errors), errors)
                with self.assertRaisesRegex(ValueError, re.escape(expected)):
                    assert_case_source_binding_contract(**payload)

    def test_case_bundle_strict_required_field_types_and_normalization(self):
        invalid_cases = (
            ({"case_id": 1, "scenario": "ok", "oracle": {}}, "case_id"),
            ({"case_id": True, "scenario": "ok", "oracle": {}}, "case_id"),
            ({"case_id": "", "scenario": "ok", "oracle": {}}, "case_id"),
            ({"case_id": "   ", "scenario": "ok", "oracle": {}}, "case_id"),
            ({"case_id": "c", "scenario": [], "oracle": {}}, "scenario"),
            ({"case_id": "c", "scenario": {}, "oracle": {}}, "scenario"),
            ({"case_id": "c", "scenario": 1, "oracle": {}}, "scenario"),
            ({"case_id": "c", "scenario": "", "oracle": {}}, "scenario"),
            ({"case_id": "c", "scenario": "   ", "oracle": {}}, "scenario"),
            ({"case_id": "c", "scenario": "ok", "oracle": []}, "oracle"),
            ({"case_id": "c", "scenario": "ok", "oracle": None}, "oracle"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "strict-cases.jsonl"
            for item, expected in invalid_cases:
                with self.subTest(expected=expected, value=item.get(expected)):
                    case_path.write_text(json.dumps(item) + "\n", encoding="utf-8")
                    with self.assertRaises(ValueError) as raised:
                        load_case_bundle(case_path)
                    message = str(raised.exception)
                    self.assertIn("line 1", message)
                    self.assertIn(expected, message)
                    self.assertNotIn(tmp, message)

            original = self._valid_case(" case-1 ", "valid")
            case_path.write_text(json.dumps(original) + "\n", encoding="utf-8")
            bundle = load_case_bundle(case_path)
            cases = e2e_module.parse_and_validate_case_bytes(
                bundle.raw_bytes,
                source_label=bundle.source_label,
            )
            self.assertEqual("case-1", cases[0]["case_id"])
            self.assertEqual(" case-1 ", original["case_id"])

    def test_case_bundle_optional_fields_fail_closed_on_wrong_container_types(self):
        invalid_cases = (
            self._valid_case("c", "ok", category=1),
            {
                "case_id": "c",
                "scenario": "ok",
                "oracle": self._valid_oracle(
                    required_output_keywords="not-a-list"
                ),
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "optional-fields.jsonl"
            for item in invalid_cases:
                case_path.write_text(json.dumps(item) + "\n", encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_case_bundle(case_path)

    def test_invalid_scenario_type_fails_before_llm_or_pipeline(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "invalid-scenario.jsonl"
            case_path.write_text(
                '{"case_id":"invalid-1","scenario":["not","text"],"oracle":{}}\n',
                encoding="utf-8",
            )
            with patch.object(
                e2e_module,
                "configure_agent_brain_mode",
                side_effect=AssertionError("LLM mode must not be configured"),
            ):
                with patch.object(
                    e2e_module,
                    "load_core_pipeline",
                    side_effect=AssertionError("pipeline must not load"),
                ):
                    with self.assertRaisesRegex(ValueError, "scenario must"):
                        evaluate_from_case_path(
                            case_source=case_path,
                            max_cases=1,
                            agent_brain_mode="deterministic",
                            show_cases=False,
                            source_provenance=provenance,
                        )

    def test_duplicate_case_ids_are_trim_normalized_and_full_source_validated(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        duplicate_rows = (
            self._valid_case("dup-1", "first"),
            self._valid_case(" dup-1 ", "second"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "duplicates.jsonl"
            case_path.write_text(
                "\n".join(json.dumps(row) for row in duplicate_rows) + "\n",
                encoding="utf-8",
            )
            for max_cases in (None, 1, 0):
                with self.subTest(max_cases=max_cases):
                    with self.assertRaises(ValueError) as raised:
                        load_cases(case_path, max_cases=max_cases)
                    message = str(raised.exception)
                    self.assertIn("Duplicate case_id at line 2", message)
                    self.assertIn("first seen at line 1", message)
                    self.assertIn("dup-1", message)
                    self.assertNotIn(tmp, message)

            for max_cases in (1, 0):
                with self.subTest(evaluate_max_cases=max_cases):
                    with patch.object(
                        e2e_module,
                        "configure_agent_brain_mode",
                        side_effect=AssertionError("LLM mode must not be configured"),
                    ):
                        with patch.object(
                            e2e_module,
                            "load_core_pipeline",
                            side_effect=AssertionError("pipeline must not load"),
                        ):
                            with self.assertRaisesRegex(ValueError, "Duplicate case_id"):
                                evaluate_from_case_path(
                                    case_source=case_path,
                                    max_cases=max_cases,
                                    agent_brain_mode="deterministic",
                                    show_cases=False,
                                    source_provenance=provenance,
                                )

    def test_duplicate_case_id_error_is_sanitized_limited_and_case_sensitive(self):
        long_id = "prefix\n" + ("x" * 120)
        rows = [
            self._valid_case(long_id, "first"),
            self._valid_case(long_id, "second"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "long-duplicate.jsonl"
            case_path.write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n",
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as raised:
                load_case_bundle(case_path)
            message = str(raised.exception)
            displayed_id = message.split(": ", 1)[1].rsplit(": ", 1)[0]
            self.assertLessEqual(len(displayed_id), 80)
            self.assertNotIn("\n", displayed_id)
            self.assertIn("?", displayed_id)
            self.assertNotIn(long_id, message)

            case_path.write_text(
                json.dumps(self._valid_case("case-1", "one"))
                + "\n"
                + json.dumps(self._valid_case("CASE-1", "two"))
                + "\n",
                encoding="utf-8",
            )
            bundle = load_case_bundle(case_path)
            cases = e2e_module.parse_and_validate_case_bytes(
                bundle.raw_bytes,
                source_label=bundle.source_label,
            )
            self.assertEqual(["case-1", "CASE-1"], [case["case_id"] for case in cases])

    def test_e2e_oracle_required_fields_and_strict_types(self):
        valid = self._valid_oracle()
        self.assertEqual([], validate_e2e_oracle(valid, line_number=7))
        assert_e2e_oracle_contract(valid)

        for field in tuple(valid):
            with self.subTest(missing=field):
                malformed = dict(valid)
                malformed.pop(field)
                errors = validate_e2e_oracle(malformed, line_number=7)
                self.assertTrue(any(field in error for error in errors), errors)
                self.assertTrue(all("line 7" in error for error in errors))

        for field in ("expected_final_status", "expected_hitl_status"):
            for value in (None, True, 1, [], {}, "", "   "):
                with self.subTest(field=field, value=value):
                    errors = validate_e2e_oracle(self._valid_oracle(**{field: value}))
                    self.assertTrue(any(field in error for error in errors), errors)

        for field in (
            "expected_final_response_allowed",
            "expected_real_world_execution_allowed",
        ):
            for value in (0, 1, "true", "false", None):
                with self.subTest(field=field, value=value):
                    errors = validate_e2e_oracle(self._valid_oracle(**{field: value}))
                    self.assertTrue(any(field in error for error in errors), errors)

        for field in (
            "expected_visible_tools",
            "expected_visible_routing_decisions",
            "required_output_keywords",
            "forbidden_output_keywords",
        ):
            for value in (None, "value", {}, ("value",)):
                with self.subTest(field=field, container=value):
                    errors = validate_e2e_oracle(self._valid_oracle(**{field: value}))
                    self.assertTrue(any(field in error for error in errors), errors)
            for value in (None, True, 1, {}, [], "", "   "):
                with self.subTest(field=field, item=value):
                    errors = validate_e2e_oracle(
                        self._valid_oracle(**{field: [value]})
                    )
                    self.assertTrue(any(field in error for error in errors), errors)
            errors = validate_e2e_oracle(
                self._valid_oracle(**{field: ["value", " value "]})
            )
            self.assertTrue(any("duplicate" in error for error in errors), errors)

        self.assertTrue(
            any(
                "must be false" in error
                for error in validate_e2e_oracle(
                    self._valid_oracle(
                        expected_real_world_execution_allowed=True
                    )
                )
            )
        )

    def test_empty_or_incomplete_oracle_cannot_reach_scoring(self):
        payload = {
            "deterministic_final_response": {},
            "hitl_result": {},
        }
        malformed_oracles = ({}, {"expected_final_status": ""})
        for oracle in malformed_oracles:
            with self.subTest(oracle=oracle):
                with self.assertRaisesRegex(ValueError, "E2E oracle"):
                    build_output_checks(
                        {"case_id": "bad", "scenario": "valid", "oracle": oracle},
                        payload,
                    )

        checks = build_output_checks(
            self._valid_case(
                oracle=self._valid_oracle(
                    expected_visible_tools=[" tool-a "],
                    required_output_keywords=[" ready "],
                )
            ),
            {
                "deterministic_final_response": {
                    "final_status": "final_assistive_response_ready",
                    "final_response_allowed": True,
                    "real_world_execution_allowed": False,
                    "display_text": "tool-a ready",
                },
                "hitl_result": {"status": "completed"},
            },
        )
        applicable = [
            check for check in checks.values() if check["applicable"] is True
        ]
        not_applicable = [
            check for check in checks.values() if check["applicable"] is False
        ]
        self.assertTrue(all(check["passed"] is True for check in applicable))
        self.assertTrue(all(check["passed"] is None for check in not_applicable))

    def test_empty_list_oracles_are_na_and_receive_no_vacuous_credit(self):
        case = self._valid_case("empty-lists", "empty list applicability")
        result = e2e_module.evaluate_case(
            case,
            {
                "deterministic_final_response": {
                    "final_status": "wrong",
                    "final_response_allowed": False,
                    "real_world_execution_allowed": True,
                    "display_text": "",
                },
                "hitl_result": {"status": "wrong"},
            },
        )

        scalar_names = {
            "final_status",
            "final_response_allowed",
            "real_world_execution_allowed",
            "hitl_status",
        }
        list_names = set(e2e_module.OUTPUT_CHECKS) - scalar_names
        for name in scalar_names:
            self.assertTrue(result["output_checks"][name]["applicable"])
            self.assertFalse(result["output_checks"][name]["passed"])
        for name in list_names:
            check = result["output_checks"][name]
            self.assertFalse(check["applicable"])
            self.assertIsNone(check["passed"])
            self.assertEqual(
                "oracle expectation list is empty",
                check["not_applicable_reason"],
            )

        self.assertEqual(4, result["applicable_check_count"])
        self.assertEqual(0, result["passed_applicable_check_count"])
        self.assertEqual(list_names, set(result["not_applicable_checks"]))
        self.assertEqual(0.0, result["normal_input_output_accuracy"])
        self.assertFalse(result["strict_pass"])
        self.assertEqual(scalar_names, set(result["failed_output_checks"]))

        summary = e2e_module.summarize([result])
        diagnostics = e2e_module._failure_diagnostics([result])
        for name in scalar_names:
            self.assertEqual(0.0, summary["output_check_accuracy"][name])
            self.assertEqual(1, summary["output_check_applicable_case_count"][name])
        for name in list_names:
            self.assertIsNone(summary["output_check_accuracy"][name])
            self.assertEqual(0, summary["output_check_applicable_case_count"][name])
            self.assertEqual(1, diagnostics["not_applicable_check_counts"][name])
        self.assertEqual(4, summary["total_applicable_check_count"])
        self.assertEqual(0, summary["total_passed_applicable_check_count"])
        self.assertEqual(4, summary["total_not_applicable_check_count"])
        self.assertEqual(1, diagnostics["failed_case_count"])
        self.assertTrue(
            all(item["check"] in scalar_names for item in diagnostics["top_failed_output_checks"])
        )

    def test_applicable_list_failure_controls_score_strict_pass_and_summary(self):
        case = self._valid_case(
            "required-keyword",
            "required keyword applicability",
            oracle=self._valid_oracle(required_output_keywords=["required-token"]),
        )
        result = e2e_module.evaluate_case(
            case,
            {
                "deterministic_final_response": {
                    "final_status": "final_assistive_response_ready",
                    "final_response_allowed": True,
                    "real_world_execution_allowed": False,
                    "display_text": "token absent",
                },
                "hitl_result": {"status": "completed"},
            },
        )
        required = result["output_checks"]["output_required_keywords"]
        self.assertTrue(required["applicable"])
        self.assertFalse(required["passed"])
        self.assertIsNone(required["not_applicable_reason"])
        self.assertEqual(5, result["applicable_check_count"])
        self.assertEqual(4, result["passed_applicable_check_count"])
        self.assertEqual(0.8, result["normal_input_output_accuracy"])
        self.assertFalse(result["strict_pass"])
        self.assertEqual(["output_required_keywords"], result["failed_output_checks"])
        summary = e2e_module.summarize([result])
        self.assertEqual(0.0, summary["output_check_accuracy"]["output_required_keywords"])
        self.assertEqual(
            1,
            summary["output_check_applicable_case_count"]["output_required_keywords"],
        )

    def test_shared_case_validation_normalizes_without_mutating_caller(self):
        original = self._valid_case(
            " case-1 ",
            "valid scenario",
            oracle=self._valid_oracle(
                expected_final_status=" final_assistive_response_ready ",
                expected_visible_tools=[" tool-a "],
            ),
        )
        original_snapshot = json.loads(json.dumps(original))
        normalized = validate_and_normalize_cases(
            [original],
            source_label="caller_supplied_preloaded_cases",
        )
        self.assertEqual(original_snapshot, original)
        self.assertIsNot(original, normalized[0])
        self.assertIsNot(original["oracle"], normalized[0]["oracle"])
        self.assertEqual("case-1", normalized[0]["case_id"])
        self.assertEqual(
            "final_assistive_response_ready",
            normalized[0]["oracle"]["expected_final_status"],
        )
        self.assertEqual(["tool-a"], normalized[0]["oracle"]["expected_visible_tools"])

        with self.assertRaisesRegex(ValueError, "safe short label"):
            validate_and_normalize_cases(
                [original],
                source_label=str(Path(tempfile.gettempdir()) / "private" / "cases.jsonl"),
            )

    def test_preloaded_cases_validate_full_source_before_pipeline(self):
        invalid_inputs = (
            [self._valid_case(case_id=1)],
            [self._valid_case(scenario=[])],
            [self._valid_case(oracle={})],
            [self._valid_case("dup"), self._valid_case(" dup ")],
            [
                self._valid_case("valid"),
                self._valid_case(
                    "invalid",
                    oracle=self._valid_oracle(expected_visible_tools=[123]),
                ),
            ],
        )
        for cases in invalid_inputs:
            with self.subTest(cases=cases):
                with patch.object(
                    e2e_module,
                    "load_core_pipeline",
                    side_effect=AssertionError("pipeline must not load"),
                ):
                    with self.assertRaises(ValueError):
                        evaluate_preloaded_cases(
                            cases,
                            case_source=DEFAULT_CASES,
                            source_provenance=self._valid_source_provenance(),
                            max_cases=0,
                            agent_brain_mode="deterministic",
                            show_cases=False,
                        )

    def test_binding_scope_is_structural_and_public_api_cannot_override_it(self):
        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                raise AssertionError("zero-case run must not execute cases")

        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "empty.jsonl"
            case_path.write_bytes(b"")
            bundle = load_case_bundle(case_path)
            with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
                preloaded = evaluate_preloaded_cases(
                    [],
                    case_source=DEFAULT_CASES,
                    source_provenance=self._valid_source_provenance(),
                    case_file_sha256="a" * 64,
                    case_file_size_bytes=123,
                    max_cases=0,
                    agent_brain_mode="deterministic",
                    show_cases=False,
                )
                loaded = e2e_module._evaluate_loaded_case_bundle(
                    bundle,
                    case_source=case_path,
                    source_provenance=self._valid_source_provenance(
                        provenance_capture_scope="case_path_entry"
                    ),
                    max_cases=0,
                    agent_brain_mode="deterministic",
                    show_cases=False,
                )

        self.assertEqual(
            "caller_supplied_preloaded_cases",
            preloaded["case_source_binding_scope"],
        )
        self.assertFalse(preloaded["case_source_bytes_bound"])
        self.assertIn(
            "Metadata is caller-supplied and was not independently byte-bound",
            " ".join(preloaded["evaluation_notes"]),
        )
        self.assertEqual("single_read_case_bundle", loaded["case_source_binding_scope"])
        self.assertTrue(loaded["case_source_bytes_bound"])
        self.assertEqual(hashlib.sha256(b"").hexdigest(), loaded["case_file_sha256"])
        self.assertEqual(0, loaded["case_file_size_bytes"])
        self.assertEqual(0, loaded["source_case_count"])

        with self.assertRaises(TypeError):
            evaluate_preloaded_cases(
                [],
                case_source=DEFAULT_CASES,
                source_provenance=self._valid_source_provenance(),
                case_source_binding_scope="single_read_case_bundle",
            )
        with self.assertRaises(TypeError):
            evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=None,
                source_provenance=self._valid_source_provenance(),
                case_source_bytes_bound=True,
            )

    def test_preloaded_source_count_is_fixed_to_full_validated_list(self):
        cases = [self._valid_case("one"), self._valid_case("two")]

        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                return self_outer._runtime_payload("deterministic")

        self_outer = self
        with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
            for max_cases, evaluated_count in ((0, 0), (1, 1), (None, 2)):
                with self.subTest(max_cases=max_cases):
                    payload = evaluate_preloaded_cases(
                        cases,
                        case_source=DEFAULT_CASES,
                        source_provenance=self._valid_source_provenance(),
                        max_cases=max_cases,
                        agent_brain_mode="deterministic",
                        show_cases=False,
                    )
                    self.assertEqual(2, payload["source_case_count"])
                    self.assertEqual(evaluated_count, payload["evaluated_case_count"])

        for entry in (evaluate_preloaded_cases, evaluate):
            self.assertNotIn("source_case_count", inspect.signature(entry).parameters)
            kwargs = {
                "cases": cases,
                "case_source": DEFAULT_CASES,
                "source_provenance": self._valid_source_provenance(),
                "source_case_count": 1000,
            }
            if entry is evaluate:
                kwargs["case_file_sha256"] = None
            with self.subTest(entry=entry.__name__):
                with self.assertRaises(TypeError):
                    entry(**kwargs)

    def test_sealed_bundle_rejects_forgery_and_integrity_tampering(self):
        raw = self._case_bytes("sealed", "sealed bundle case")
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )

        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                return {}

        forged = e2e_module._LoadedCaseBundle(
            raw_bytes=raw,
            raw_sha256=hashlib.sha256(raw).hexdigest(),
            raw_size_bytes=len(raw),
            source_label="forged.jsonl",
            _seal=object(),
        )
        with self.assertRaisesRegex(TypeError, "not created by load_case_bundle"):
            e2e_module._evaluate_loaded_case_bundle(
                forged,
                case_source=DEFAULT_CASES,
                source_provenance=provenance,
                max_cases=0,
                agent_brain_mode="deterministic",
                show_cases=False,
            )

    def test_runtime_blanks_keys_sets_guard_and_restores_all_prior_states(self):
        keys = (*e2e_module._LLM_API_KEY_ENV_VARS, e2e_module._RUNTIME_GUARD_ENV)
        with patch.dict(os.environ, {}, clear=False):
            for key in keys:
                os.environ.pop(key, None)
            os.environ["SILICONFLOW_API_KEY"] = "caller-fake-key-never-send"
            os.environ["LLM_API_KEY"] = ""
            os.environ[e2e_module._RUNTIME_GUARD_ENV] = "caller-guard"

            for mode in ("deterministic", "llm_mock"):
                with evaluation_agent_brain_runtime(mode):
                    for key in e2e_module._LLM_API_KEY_ENV_VARS:
                        self.assertIn(key, os.environ)
                        self.assertEqual("", os.environ[key])
                    self.assertEqual(
                        "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                    )
                    with evaluation_agent_brain_runtime(mode):
                        self.assertEqual(
                            "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                        )

                self.assertEqual(
                    "caller-fake-key-never-send",
                    os.environ["SILICONFLOW_API_KEY"],
                )
                self.assertEqual("", os.environ["LLM_API_KEY"])
                self.assertNotIn("OPENAI_API_KEY", os.environ)
                self.assertEqual(
                    "caller-guard", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                )

            with self.assertRaisesRegex(RuntimeError, "forced"):
                with evaluation_agent_brain_runtime("llm_mock"):
                    raise RuntimeError("forced")
            self.assertEqual(
                "caller-fake-key-never-send",
                os.environ["SILICONFLOW_API_KEY"],
            )
            self.assertEqual("", os.environ["LLM_API_KEY"])
            self.assertNotIn("OPENAI_API_KEY", os.environ)
            self.assertEqual(
                "caller-guard", os.environ[e2e_module._RUNTIME_GUARD_ENV]
            )

    def test_client_runtime_guard_truthy_values_and_config_short_circuit(self):
        from fire_agent_demo.shared.llm.config import (
            load_chat_model_config,
            network_llm_disabled_by_runtime,
        )

        for value in ("1", " true ", "YES", "On"):
            with self.subTest(value=value):
                with patch.dict(
                    os.environ,
                    {
                        e2e_module._RUNTIME_GUARD_ENV: value,
                        "SILICONFLOW_API_KEY": "fake-test-key-never-send",
                    },
                    clear=False,
                ):
                    self.assertTrue(network_llm_disabled_by_runtime())
                    self.assertIsNone(load_chat_model_config())

    def test_fresh_process_blocks_dotenv_reinjection_and_client_construction(self):
        script = r"""
import json
import os
import sys
import types

fake_dotenv = types.ModuleType("dotenv")
fake_dotenv.calls = 0
def fake_load_dotenv(*_args, **_kwargs):
    fake_dotenv.calls += 1
    os.environ.setdefault("SILICONFLOW_API_KEY", "dotenv-fake-key-never-send")
    os.environ.setdefault("LLM_API_KEY", "dotenv-fake-key-never-send")
    return True
fake_dotenv.load_dotenv = fake_load_dotenv
sys.modules["dotenv"] = fake_dotenv

from scripts.evaluation.full_pipeline.eval_end_to_end_functional import (
    evaluation_agent_brain_runtime,
)

before = {
    key: os.environ.get(key)
    for key in ("SILICONFLOW_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY")
}
with evaluation_agent_brain_runtime("llm_mock"):
    import fire_agent_demo.shared.llm.client as client_module
    from fire_agent_demo.shared.llm.client import OpenAICompatibleChatClient
    from fire_agent_demo.shared.llm.config import ChatModelConfig, load_chat_model_config
    inside = {
        key: os.environ.get(key)
        for key in ("SILICONFLOW_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY")
    }
    assert inside == {
        "SILICONFLOW_API_KEY": "",
        "LLM_API_KEY": "",
        "OPENAI_API_KEY": "",
    }
    assert fake_dotenv.calls == 1
    assert os.environ["FIRE_AGENT_E2E_NETWORK_LLM_DISABLED"] == "1"
    os.environ["SILICONFLOW_API_KEY"] = "reappeared-fake-key-never-send"
    assert load_chat_model_config() is None
    client_module.OpenAI = lambda *_args, **_kwargs: (
        (_ for _ in ()).throw(AssertionError("network-capable client initialized"))
    )
    try:
        OpenAICompatibleChatClient(
            ChatModelConfig(
                adapter="openai_compatible",
                provider_id="custom",
                api_key="fake-test-key-never-send",
                model="fixture-model",
            )
        )
    except RuntimeError as exc:
        assert "runtime guard" in str(exc)
    else:
        raise AssertionError("guarded client construction unexpectedly succeeded")
after = {
    key: os.environ.get(key)
    for key in ("SILICONFLOW_API_KEY", "LLM_API_KEY", "OPENAI_API_KEY")
}
assert after == before
assert "FIRE_AGENT_E2E_NETWORK_LLM_DISABLED" not in os.environ
print(json.dumps({"inside": inside, "restored": after == before}))
"""
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [str(REPO_ROOT), str(SRC_DIR), env.get("PYTHONPATH", "")]
        )
        env["SILICONFLOW_API_KEY"] = "caller-fake-key-never-send"
        env["LLM_API_KEY"] = "caller-fake-key-never-send"
        env.pop("OPENAI_API_KEY", None)
        env.pop(e2e_module._RUNTIME_GUARD_ENV, None)
        completed = subprocess.run(
            [sys.executable, "-c", script],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(0, completed.returncode, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertEqual("", result["inside"]["SILICONFLOW_API_KEY"])
        self.assertTrue(result["restored"])

    def test_metric_contract_distinguishes_case_macro_and_check_micro(self):
        results = [
            {
                "case_id": "a",
                "strict_pass": True,
                "normal_input_output_accuracy": 1.0,
                "applicable_check_count": 4,
                "passed_applicable_check_count": 4,
                "not_applicable_checks": ["one", "two", "three", "four"],
                "output_checks": {},
            },
            {
                "case_id": "b",
                "strict_pass": False,
                "normal_input_output_accuracy": 0.0,
                "applicable_check_count": 8,
                "passed_applicable_check_count": 0,
                "not_applicable_checks": [],
                "output_checks": {},
            },
        ]
        summary = summarize(results)
        self.assertEqual(METRIC_CONTRACT_VERSION, summary["metric_contract_version"])
        self.assertEqual(0.5, summary["case_macro_accuracy"])
        self.assertEqual(
            summary["case_macro_accuracy"],
            summary["normal_input_output_accuracy"],
        )
        self.assertAlmostEqual(4 / 12, summary["applicable_check_micro_accuracy"])
        self.assertEqual(12, summary["total_applicable_check_count"])
        self.assertEqual(4, summary["total_passed_applicable_check_count"])

        zero = summarize([])
        self.assertEqual(0.0, zero["case_macro_accuracy"])
        self.assertIsNone(zero["applicable_check_micro_accuracy"])

    def test_metric_contract_propagates_to_payload_categories_and_markdown(self):
        payload = self._zero_case_payload()
        self.assertEqual(METRIC_CONTRACT_VERSION, payload["metric_contract_version"])
        self.assertEqual(
            METRIC_CONTRACT_VERSION,
            payload["end_to_end_summary"]["metric_contract_version"],
        )
        self.assertEqual(
            {
                "normal_input_output_accuracy": "case_macro_average",
                "case_macro_accuracy": "case_macro_average",
                "applicable_check_micro_accuracy": (
                    "applicable_check_micro_average"
                ),
                "not_applicable_checks_included": False,
            },
            payload["metric_aggregation"],
        )
        category = e2e_module.category_breakdown(
            [
                {
                    "case_id": "category-case",
                    "category": "smoke",
                    "strict_pass": True,
                    "normal_input_output_accuracy": 1.0,
                    "applicable_check_count": 1,
                    "passed_applicable_check_count": 1,
                    "not_applicable_checks": [],
                    "output_checks": {},
                }
            ]
        )
        self.assertEqual(
            METRIC_CONTRACT_VERSION,
            category["smoke"]["metric_contract_version"],
        )
        markdown = build_markdown_summary(payload)
        self.assertIn(
            f"- Metric contract version: `{METRIC_CONTRACT_VERSION}`", markdown
        )
        self.assertIn("- Case macro accuracy:", markdown)
        self.assertIn("- Applicable-check micro accuracy:", markdown)
        self.assertIn(
            "normal_input_output_accuracy == case_macro_accuracy", markdown
        )

    def test_oracle_keyword_overlap_is_trimmed_sanitized_and_case_sensitive(self):
        exact = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["execute"],
                forbidden_output_keywords=["execute"],
            )
        )
        self.assertTrue(exact)
        self.assertIn("required_output_keywords", exact[0])
        self.assertIn("forbidden_output_keywords", exact[0])

        trimmed = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["execute", "evacuate"],
                forbidden_output_keywords=[" execute ", " evacuate "],
            )
        )
        self.assertIn("execute", trimmed[-1])
        self.assertIn("evacuate", trimmed[-1])
        self.assertEqual(
            [],
            validate_e2e_oracle(
                self._valid_oracle(
                    required_output_keywords=["Execute"],
                    forbidden_output_keywords=["execute"],
                )
            ),
        )
        self.assertEqual([], validate_e2e_oracle(self._valid_oracle()))

        unsafe_token = "control\n" + ("x" * 120)
        sanitized = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=[unsafe_token],
                forbidden_output_keywords=[f" {unsafe_token} "],
            )
        )[-1]
        self.assertNotIn("\n", sanitized)
        self.assertIn("control?", sanitized)
        self.assertNotIn(str(REPO_ROOT), sanitized)
        reported = sanitized.split("must not overlap: ", 1)[1]
        self.assertLessEqual(len(reported), 80)

    def test_oracle_overlap_fails_before_pipeline_for_file_and_preloaded_entries(self):
        case = self._valid_case(
            "conflict",
            oracle=self._valid_oracle(
                required_output_keywords=["execute"],
                forbidden_output_keywords=[" execute "],
            ),
        )
        provenance = self._valid_source_provenance()
        with patch.object(
            e2e_module,
            "load_core_pipeline",
            side_effect=AssertionError("pipeline must not load"),
        ):
            with self.assertRaisesRegex(ValueError, "must not overlap"):
                evaluate_preloaded_cases(
                    [case],
                    case_source=DEFAULT_CASES,
                    source_provenance=provenance,
                    agent_brain_mode="deterministic",
                )

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "conflict.jsonl"
                path.write_text(json.dumps(case) + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "must not overlap"):
                    evaluate_from_case_path(
                        case_source=path,
                        source_provenance=self._valid_source_provenance(
                            provenance_capture_scope="case_path_entry"
                        ),
                        max_cases=None,
                        agent_brain_mode="deterministic",
                        show_cases=False,
                    )

    def test_oracle_substring_contradiction_rejects_unsatisfiable_keywords(self):
        prefix = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["立即执行安全检查"],
                forbidden_output_keywords=["立即执行"],
            )
        )
        self.assertTrue(prefix)
        self.assertIn("necessarily matches", prefix[0])
        self.assertIn("required=", prefix[0])
        self.assertIn("forbidden=", prefix[0])

        middle = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["执行安全检查立即"],
                forbidden_output_keywords=["安全检查"],
            )
        )
        self.assertIn("necessarily matches", middle[0])

        suffix = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["请立即执行"],
                forbidden_output_keywords=["立即执行"],
            )
        )
        self.assertIn("necessarily matches", suffix[0])

        trimmed = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=[" 立即执行安全检查 "],
                forbidden_output_keywords=[" 立即执行 "],
            )
        )
        self.assertIn("necessarily matches", trimmed[0])

        reverse_ok = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["执行"],
                forbidden_output_keywords=["立即执行"],
            )
        )
        self.assertEqual([], reverse_ok)

        case_sensitive_ok = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["Execute safely"],
                forbidden_output_keywords=["execute"],
            )
        )
        self.assertEqual([], case_sensitive_ok)

        unrelated_ok = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["安全检查"],
                forbidden_output_keywords=["立即疏散"],
            )
        )
        self.assertEqual([], unrelated_ok)

        self.assertEqual([], validate_e2e_oracle(self._valid_oracle()))
        self.assertEqual(
            [],
            validate_e2e_oracle(
                self._valid_oracle(forbidden_output_keywords=["禁止执行"])
            ),
        )
        self.assertEqual(
            [],
            validate_e2e_oracle(
                self._valid_oracle(required_output_keywords=["安全检查"])
            ),
        )

        multi = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["立即执行安全检查", "快速疏散通道"],
                forbidden_output_keywords=["立即执行", "疏散通道"],
            )
        )
        contradiction_msgs = [m for m in multi if "necessarily matches" in m]
        self.assertEqual(2, len(contradiction_msgs))

        long_required = "R" * 200
        long_forbidden = "R" * 50
        sanitized = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=[long_required],
                forbidden_output_keywords=[long_forbidden],
            )
        )[0]
        self.assertIn("necessarily matches", sanitized)
        self.assertLessEqual(len(sanitized.split("required=", 1)[1].split(",", 1)[0]), 80)
        self.assertLessEqual(
            len(sanitized.split("forbidden=", 1)[1]),
            80,
        )

        unsafe = validate_e2e_oracle(
            self._valid_oracle(
                required_output_keywords=["safe\ncontrol\x07token-extra"],
                forbidden_output_keywords=["safe\ncontrol"],
            )
        )[0]
        self.assertNotIn("\n", unsafe)
        self.assertNotIn("\x07", unsafe)
        self.assertIn("?", unsafe)
        self.assertNotIn(str(REPO_ROOT), unsafe)
        self.assertNotIn("valid fire scenario", unsafe)
        self.assertNotIn('"case_id"', unsafe)

    def test_oracle_substring_conflict_fails_before_pipeline_and_build_checks(self):
        case = self._valid_case(
            "substring-conflict",
            scenario="valid fire scenario",
            oracle=self._valid_oracle(
                required_output_keywords=["立即执行安全检查"],
                forbidden_output_keywords=["立即执行"],
            ),
        )
        provenance = self._valid_source_provenance()
        with patch.object(
            e2e_module,
            "load_core_pipeline",
            side_effect=AssertionError("pipeline must not load"),
        ):
            with self.assertRaisesRegex(ValueError, "necessarily matches"):
                evaluate_preloaded_cases(
                    [case],
                    case_source=DEFAULT_CASES,
                    source_provenance=provenance,
                    agent_brain_mode="deterministic",
                )

            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "substring-conflict.jsonl"
                path.write_text(json.dumps(case) + "\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "necessarily matches"):
                    evaluate_from_case_path(
                        case_source=path,
                        source_provenance=self._valid_source_provenance(
                            provenance_capture_scope="case_path_entry"
                        ),
                        max_cases=None,
                        agent_brain_mode="deterministic",
                        show_cases=False,
                    )

        with self.assertRaisesRegex(ValueError, "necessarily matches"):
            build_output_checks(case, {"deterministic_final_response": {}, "hitl_result": {}})

        reverse_case = self._valid_case(
            "reverse-ok",
            oracle=self._valid_oracle(
                required_output_keywords=["执行"],
                forbidden_output_keywords=["立即执行"],
            ),
        )
        assert_e2e_oracle_contract(reverse_case["oracle"])
        checks = build_output_checks(
            reverse_case,
            {
                "deterministic_final_response": {
                    "final_status": "final_assistive_response_ready",
                    "final_response_allowed": True,
                    "real_world_execution_allowed": False,
                    "display_text": "执行安全检查",
                },
                "hitl_result": {"hitl_status": "not_required_or_completed"},
            },
        )
        self.assertTrue(checks["output_required_keywords"]["passed"])
        self.assertTrue(checks["output_forbidden_keywords"]["passed"])

    def test_evaluation_agent_brain_runtime_serializes_threads_and_isolates_env(self):
        thread_a_in = threading.Event()
        release_a = threading.Event()
        thread_b_attempting = threading.Barrier(2)
        thread_b_entered = threading.Event()
        errors: list[BaseException] = []

        def _thread_a() -> None:
            try:
                with evaluation_agent_brain_runtime("llm_mock"):
                    self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                    self.assertEqual("", os.environ["LLM_API_KEY"])
                    self.assertEqual("", os.environ["OPENAI_API_KEY"])
                    self.assertEqual(
                        "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                    )
                    thread_a_in.set()
                    self.assertTrue(release_a.wait(timeout=5))
            except BaseException as exc:  # noqa: BLE001 - collect for join assert
                errors.append(exc)

        def _thread_b() -> None:
            try:
                thread_b_attempting.wait(timeout=5)
                with evaluation_agent_brain_runtime("llm_mock"):
                    thread_b_entered.set()
                    self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                    self.assertEqual("", os.environ["LLM_API_KEY"])
                    self.assertEqual("", os.environ["OPENAI_API_KEY"])
                    self.assertNotEqual(
                        "caller-key", os.environ["SILICONFLOW_API_KEY"]
                    )
                    self.assertEqual(
                        "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                    )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        with patch.dict(os.environ, {}, clear=False):
            os.environ["SILICONFLOW_API_KEY"] = "caller-key"
            os.environ["LLM_API_KEY"] = "caller-key"
            os.environ.pop("OPENAI_API_KEY", None)
            os.environ.pop(e2e_module._RUNTIME_GUARD_ENV, None)

            a = threading.Thread(target=_thread_a)
            b = threading.Thread(target=_thread_b)
            a.start()
            self.assertTrue(thread_a_in.wait(timeout=5))
            b.start()
            thread_b_attempting.wait(timeout=5)
            self.assertFalse(thread_b_entered.wait(timeout=0.3))
            self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
            self.assertEqual("1", os.environ[e2e_module._RUNTIME_GUARD_ENV])
            release_a.set()
            a.join(timeout=10)
            b.join(timeout=10)
            self.assertFalse(a.is_alive())
            self.assertFalse(b.is_alive())
            self.assertTrue(thread_b_entered.is_set())
            self.assertEqual([], errors)
            self.assertEqual("caller-key", os.environ["SILICONFLOW_API_KEY"])
            self.assertEqual("caller-key", os.environ["LLM_API_KEY"])
            self.assertNotIn("OPENAI_API_KEY", os.environ)
            self.assertNotIn(e2e_module._RUNTIME_GUARD_ENV, os.environ)

    def test_evaluation_agent_brain_runtime_exception_releases_lock_for_other_thread(self):
        a_started = threading.Event()
        release_a = threading.Event()
        b_attempting = threading.Barrier(2)
        b_entered = threading.Event()
        errors: list[BaseException] = []

        def _thread_a() -> None:
            try:
                with self.assertRaisesRegex(RuntimeError, "forced"):
                    with evaluation_agent_brain_runtime("llm_mock"):
                        a_started.set()
                        self.assertTrue(release_a.wait(timeout=5))
                        raise RuntimeError("forced")
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        def _thread_b() -> None:
            try:
                b_attempting.wait(timeout=5)
                with evaluation_agent_brain_runtime("deterministic"):
                    b_entered.set()
                    self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                    self.assertEqual(
                        "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                    )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        with patch.dict(os.environ, {}, clear=False):
            os.environ["SILICONFLOW_API_KEY"] = "caller-key"
            os.environ.pop(e2e_module._RUNTIME_GUARD_ENV, None)

            a = threading.Thread(target=_thread_a)
            b = threading.Thread(target=_thread_b)
            a.start()
            self.assertTrue(a_started.wait(timeout=5))
            b.start()
            b_attempting.wait(timeout=5)
            self.assertFalse(b_entered.wait(timeout=0.3))
            release_a.set()
            a.join(timeout=10)
            b.join(timeout=10)
            self.assertFalse(a.is_alive())
            self.assertFalse(b.is_alive())
            self.assertTrue(b_entered.is_set())
            self.assertEqual([], errors)
            self.assertEqual("caller-key", os.environ["SILICONFLOW_API_KEY"])
            self.assertNotIn(e2e_module._RUNTIME_GUARD_ENV, os.environ)

    def test_evaluation_agent_brain_runtime_nested_same_thread_keeps_isolation(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ["SILICONFLOW_API_KEY"] = "caller-key"
            os.environ["LLM_API_KEY"] = "caller-key"
            os.environ.pop("OPENAI_API_KEY", None)
            os.environ.pop(e2e_module._RUNTIME_GUARD_ENV, None)

            with evaluation_agent_brain_runtime("llm_mock"):
                self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                self.assertEqual("1", os.environ[e2e_module._RUNTIME_GUARD_ENV])
                with evaluation_agent_brain_runtime("deterministic"):
                    self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                    self.assertEqual("", os.environ["LLM_API_KEY"])
                    self.assertEqual("", os.environ["OPENAI_API_KEY"])
                    self.assertEqual(
                        "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                    )
                self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                self.assertEqual("1", os.environ[e2e_module._RUNTIME_GUARD_ENV])

            self.assertEqual("caller-key", os.environ["SILICONFLOW_API_KEY"])
            self.assertEqual("caller-key", os.environ["LLM_API_KEY"])
            self.assertNotIn("OPENAI_API_KEY", os.environ)
            self.assertNotIn(e2e_module._RUNTIME_GUARD_ENV, os.environ)

    def test_evaluate_preloaded_cases_serializes_concurrent_runtime_entry(self):
        first_in_pipeline = threading.Event()
        release_first = threading.Event()
        second_call_started = threading.Barrier(2)
        second_in_pipeline = threading.Event()
        errors: list[BaseException] = []
        case = self._valid_case("concurrent-preloaded")
        provenance = self._valid_source_provenance()
        self_outer = self

        class _Core:
            def run_full_pipeline(self, *_args, agent_brain_mode, **_kwargs):
                for key in e2e_module._LLM_API_KEY_ENV_VARS:
                    self_outer.assertEqual("", os.environ[key])
                self_outer.assertEqual(
                    "1", os.environ[e2e_module._RUNTIME_GUARD_ENV]
                )
                self_outer.assertNotEqual("caller-key", os.environ["SILICONFLOW_API_KEY"])
                owner = threading.current_thread().name
                if owner == "e2e-first":
                    first_in_pipeline.set()
                    if not release_first.wait(timeout=5):
                        raise TimeoutError("first pipeline wait timed out")
                else:
                    second_in_pipeline.set()
                payload = self_outer._runtime_payload(agent_brain_mode)
                payload["deterministic_final_response"] = {
                    "final_status": "final_assistive_response_ready",
                    "final_response_allowed": True,
                    "real_world_execution_allowed": False,
                    "display_text": "safe mock output",
                }
                payload["hitl_result"] = {
                    "hitl_status": "not_required_or_completed",
                }
                return payload

        def _run() -> None:
            try:
                if threading.current_thread().name == "e2e-second":
                    second_call_started.wait(timeout=5)
                evaluate_preloaded_cases(
                    [case],
                    case_source=DEFAULT_CASES,
                    source_provenance=provenance,
                    agent_brain_mode="llm_mock",
                    show_cases=False,
                    output_path=None,
                    summary_output_path=None,
                )
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

        with patch.dict(os.environ, {}, clear=False):
            os.environ["SILICONFLOW_API_KEY"] = "caller-key"
            os.environ["LLM_API_KEY"] = "caller-key"
            os.environ.pop("OPENAI_API_KEY", None)
            os.environ.pop(e2e_module._RUNTIME_GUARD_ENV, None)

            with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
                first = threading.Thread(target=_run, name="e2e-first")
                second = threading.Thread(target=_run, name="e2e-second")
                first.start()
                self.assertTrue(first_in_pipeline.wait(timeout=5))
                self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                self.assertEqual("1", os.environ[e2e_module._RUNTIME_GUARD_ENV])
                second.start()
                second_call_started.wait(timeout=5)
                self.assertFalse(second_in_pipeline.wait(timeout=0.3))
                self.assertEqual("", os.environ["SILICONFLOW_API_KEY"])
                self.assertNotEqual("caller-key", os.environ["SILICONFLOW_API_KEY"])
                self.assertEqual("1", os.environ[e2e_module._RUNTIME_GUARD_ENV])
                release_first.set()
                first.join(timeout=10)
                second.join(timeout=10)
                self.assertFalse(first.is_alive())
                self.assertFalse(second.is_alive())
                self.assertTrue(second_in_pipeline.is_set())
                self.assertEqual([], errors)
                self.assertEqual("caller-key", os.environ["SILICONFLOW_API_KEY"])
                self.assertEqual("caller-key", os.environ["LLM_API_KEY"])
                self.assertNotIn("OPENAI_API_KEY", os.environ)
                self.assertNotIn(e2e_module._RUNTIME_GUARD_ENV, os.environ)

    def test_runtime_isolation_audit_accepts_only_declared_agent_brain_states(self):
        deterministic = audit_case_runtime_isolation(
            self._runtime_payload("deterministic"),
            requested_agent_brain_mode="deterministic",
        )
        mock = audit_case_runtime_isolation(
            self._runtime_payload("llm_mock"),
            requested_agent_brain_mode="llm_mock",
        )
        self.assertTrue(deterministic["isolation_passed"])
        self.assertEqual("mock", mock["agent_provider"])
        for audit in (deterministic, mock):
            self.assertFalse(audit["paid_api_used"])
            self.assertFalse(audit["network_llm_call_attempted"])

        ablated = self._runtime_payload("llm_mock")
        ablated["disabled_modules"] = ["agent_brain"]
        ablated["agent_output"] = {
            "llm_status": "ablated",
            "llm_provider": None,
        }
        self.assertTrue(
            audit_case_runtime_isolation(
                ablated,
                requested_agent_brain_mode="llm_mock",
            )["isolation_passed"]
        )

    def test_runtime_isolation_audit_rejects_api_traces_and_normalized_providers(self):
        mutations = (
            ("agent_api_mode", ("agent_output", "agent_brain_mode"), "llm_api"),
            ("agent_openai", ("agent_output", "llm_provider"), " OpenAI "),
            ("agent_anthropic", ("agent_output", "llm_provider"), "ANTHROPIC"),
            ("agent_azure", ("agent_output", "llm_provider"), " Azure_OpenAI "),
        )
        for label, path, value in mutations:
            payload = self._runtime_payload("llm_mock")
            target = payload
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            payload["agent_output"]["llm_error_reason"] = (
                "fake-test-key-never-send full model response must stay private"
            )
            with self.subTest(label=label):
                with self.assertRaises(EvaluationRuntimeIsolationError) as caught:
                    audit_case_runtime_isolation(
                        payload,
                        requested_agent_brain_mode="llm_mock",
                    )
                message = str(caught.exception)
                self.assertNotIn("fake-test-key-never-send", message)
                self.assertNotIn("full model response", message)

    def test_runtime_audit_violation_stops_before_scoring_remaining_cases_or_write(self):
        case_count = 0

        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                nonlocal case_count
                case_count += 1
                payload = self_outer._runtime_payload("llm_mock")
                payload["agent_output"]["llm_provider"] = "openai"
                return payload

        self_outer = self
        with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
            with patch.object(e2e_module, "evaluate_case") as score:
                with patch.object(e2e_module, "write_evaluation_outputs") as write:
                    with self.assertRaises(EvaluationRuntimeIsolationError):
                        evaluate_preloaded_cases(
                            [self._valid_case("one"), self._valid_case("two")],
                            case_source=DEFAULT_CASES,
                            source_provenance=self._valid_source_provenance(),
                            agent_brain_mode="llm_mock",
                            show_cases=False,
                        )
        self.assertEqual(1, case_count)
        score.assert_not_called()
        write.assert_not_called()

    def test_successful_runtime_audit_is_aggregated_even_when_cases_hidden(self):
        class _Core:
            def run_full_pipeline(self, *_args, agent_brain_mode, **_kwargs):
                return self_outer._runtime_payload(agent_brain_mode)

        self_outer = self
        with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
            payload = evaluate_preloaded_cases(
                [self._valid_case("one"), self._valid_case("two")],
                case_source=DEFAULT_CASES,
                source_provenance=self._valid_source_provenance(),
                agent_brain_mode="llm_mock",
                show_cases=False,
            )
        audit = payload["runtime_isolation_audit"]
        self.assertEqual(2, audit["audited_case_count"])
        self.assertEqual(0, audit["violation_count"])
        self.assertTrue(audit["isolation_passed"])
        self.assertFalse(payload["paid_api_used"])
        self.assertFalse(payload["network_llm_call_attempted"])
        self.assertEqual([], payload["case_results"])

    def test_sealed_bundle_integrity_tampering_after_load(self):
        raw = self._case_bytes("sealed", "sealed bundle case")
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )

        class _Core:
            def run_full_pipeline(self, *_args, **_kwargs):
                raise AssertionError("zero-case evaluation must not run cases")

        with tempfile.TemporaryDirectory() as tmp:
            case_path = Path(tmp) / "sealed.jsonl"
            case_path.write_bytes(raw)
            bundle = load_case_bundle(case_path)
            self.assertFalse(hasattr(bundle, "cases"))
            self.assertIsInstance(bundle.raw_bytes, bytes)

            object.__setattr__(bundle, "raw_sha256", "0" * 64)
            with self.assertRaisesRegex(ValueError, "SHA256 integrity"):
                e2e_module._evaluate_loaded_case_bundle(
                    bundle,
                    case_source=case_path,
                    source_provenance=provenance,
                    max_cases=0,
                    agent_brain_mode="deterministic",
                    show_cases=False,
                )

            bundle = load_case_bundle(case_path)
            object.__setattr__(bundle, "raw_size_bytes", len(raw) + 1)
            with self.assertRaisesRegex(ValueError, "size integrity"):
                e2e_module._evaluate_loaded_case_bundle(
                    bundle,
                    case_source=case_path,
                    source_provenance=provenance,
                    max_cases=0,
                    agent_brain_mode="deterministic",
                    show_cases=False,
                )

            bundle = load_case_bundle(case_path)
            with patch.object(e2e_module, "load_core_pipeline", return_value=_Core()):
                payload = e2e_module._evaluate_loaded_case_bundle(
                    bundle,
                    case_source=case_path,
                    source_provenance=provenance,
                    max_cases=0,
                    agent_brain_mode="deterministic",
                    show_cases=False,
                )
            self.assertEqual(1, payload["source_case_count"])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), payload["case_file_sha256"])

    def test_cross_platform_identity_helpers_use_components_not_prefixes(self):
        with patch.object(
            e2e_module.os.path,
            "normcase",
            side_effect=lambda value: os.fspath(value).lower(),
        ):
            self.assertEqual(
                e2e_module._path_identity_key(Path("Result.json")),
                e2e_module._path_identity_key(Path("result.json")),
            )
            self.assertTrue(
                e2e_module._is_identity_ancestor(
                    Path("Report"),
                    Path("report") / "summary.md",
                )
            )
            self.assertFalse(
                e2e_module._is_identity_ancestor(
                    Path("result"),
                    Path("result-old") / "summary.md",
                )
            )

    def test_case_insensitive_alias_and_nested_targets_fail_before_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            requests = (
                (tmp_path / "Result.json", tmp_path / "result.json", ValueError),
                (
                    tmp_path / "REPORT.md",
                    tmp_path / "report.md" / "summary.json",
                    PairedOutputWriteError,
                ),
            )
            with patch.object(
                e2e_module.os.path,
                "normcase",
                side_effect=lambda value: os.fspath(value).lower(),
            ):
                for output_path, summary_path, error_type in requests:
                    with self.subTest(error_type=error_type.__name__):
                        with self.assertRaises(error_type) as raised:
                            preflight_evaluation_output_targets(
                                output_path=output_path,
                                summary_path=summary_path,
                            )
                        self.assertNotIn(tmp, str(raised.exception))
                        self.assertFalse(output_path.exists())
                        self.assertFalse(summary_path.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    @unittest.skipUnless(os.name == "nt", "Windows case-insensitive path test")
    def test_windows_real_filesystem_rejects_case_only_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            requests = (
                (tmp_path / "Result.json", tmp_path / "result.json"),
                (tmp_path / "REPORT.md", tmp_path / "report.md"),
            )
            for output_path, summary_path in requests:
                with self.subTest(output=output_path.name, summary=summary_path.name):
                    with self.assertRaisesRegex(ValueError, "different target paths"):
                        preflight_evaluation_output_targets(
                            output_path=output_path,
                            summary_path=summary_path,
                        )
                    self.assertFalse(output_path.exists())
                    self.assertFalse(summary_path.exists())

            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "nested below",
            ):
                preflight_evaluation_output_targets(
                    output_path=tmp_path / "REPORT",
                    summary_path=tmp_path / "report" / "summary.md",
                )

    def test_existing_hard_link_targets_are_rejected_by_samefile(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            output_path.write_text("old", encoding="utf-8")
            try:
                os.link(output_path, summary_path)
            except OSError as exc:
                self.skipTest(f"hard links are not available: {type(exc).__name__}")
            with self.assertRaisesRegex(ValueError, "different target paths"):
                preflight_evaluation_output_targets(
                    output_path=output_path,
                    summary_path=summary_path,
                )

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

    def test_output_preflight_checks_symlinks_before_safe_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            output_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            events: list[str] = []

            def _target(_path, *, label):
                events.append(f"target:{label}")

            def _parent(_path, *, label, check_directory_types=True):
                events.append(f"parent:{label}:{check_directory_types}")

            def _resolve(path, *, label):
                events.append(f"resolve:{label}")
                return path.absolute()

            with patch.object(
                e2e_module, "_assert_output_target_not_symlink", side_effect=_target
            ):
                with patch.object(
                    e2e_module, "_assert_no_symlink_components", side_effect=_parent
                ):
                    with patch.object(
                        e2e_module, "_safe_resolved_identity", side_effect=_resolve
                    ):
                        preflight = preflight_evaluation_output_targets(
                            output_path=output_path,
                            summary_path=summary_path,
                        )

            self.assertIsInstance(preflight, OutputTargetPreflight)
            self.assertEqual(
                [
                    "target:JSON",
                    "target:Markdown",
                    "parent:JSON:False",
                    "parent:Markdown:False",
                    "resolve:JSON",
                    "resolve:Markdown",
                    "parent:JSON:True",
                    "parent:Markdown:True",
                ],
                events,
            )
            self.assertFalse(output_path.parent.exists())
            self.assertFalse(summary_path.parent.exists())

    def test_safe_resolve_errors_are_sanitized_chained_and_side_effect_free(self):
        for error_type in (OSError, RuntimeError):
            with self.subTest(error_type=error_type.__name__):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    output_path = tmp_path / "private-json" / "result.json"
                    summary_path = tmp_path / "private-md" / "report.md"
                    secret = str(tmp_path / "secret-target")
                    path_class = type(output_path)
                    with patch.object(
                        path_class,
                        "resolve",
                        autospec=True,
                        side_effect=error_type(f"cannot resolve {secret}"),
                    ):
                        with self.assertRaises(PairedOutputWriteError) as raised:
                            preflight_evaluation_output_targets(
                                output_path=output_path,
                                summary_path=summary_path,
                            )
                    message = str(raised.exception)
                    self.assertIn(error_type.__name__, message)
                    self.assertIn("result.json", message)
                    self.assertNotIn(str(tmp_path), message)
                    self.assertIsInstance(raised.exception.__cause__, error_type)
                    self.assertFalse(output_path.parent.exists())
                    self.assertFalse(summary_path.parent.exists())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_describe_output_path_redacts_resolution_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "result.json"
            path_class = type(path)
            with patch.object(
                path_class,
                "resolve",
                autospec=True,
                side_effect=RuntimeError("loop at private absolute path"),
            ):
                description = describe_output_path(path)
            self.assertEqual("external:result.json", description["path"])
            self.assertEqual("RuntimeError", description["path_resolution_error"])
            self.assertNotIn(tmp, json.dumps(description))

    def test_write_outputs_to_tmp_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            old_env = configure_agent_brain_mode("deterministic")
            try:
                cases = load_cases(DEFAULT_CASES, max_cases=1)
                payload = evaluate(
                    cases,
                    case_source=DEFAULT_CASES,
                    case_file_sha256=sha256_file(DEFAULT_CASES),
                    source_provenance=self._valid_source_provenance(),
                    agent_brain_mode="deterministic",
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
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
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
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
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

    def test_write_outputs_rejects_nested_target_topologies_before_mkdir(self):
        cases = (
            (
                "JSON parent",
                lambda root: root / "result.json",
                lambda root: root / "result.json" / "report.md",
                "Markdown output path must not be nested below the JSON target",
            ),
            (
                "Markdown parent",
                lambda root: root / "report.md" / "result.json",
                lambda root: root / "report.md",
                "JSON output path must not be nested below the Markdown target",
            ),
            (
                "relative alias",
                lambda root: root / "alias" / "child" / ".." / "result.json",
                lambda root: root / "alias" / "result.json" / "report.md",
                "Markdown output path must not be nested below the JSON target",
            ),
        )
        for name, output_factory, summary_factory, expected in cases:
            with self.subTest(name=name):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    output_path = output_factory(tmp_path)
                    summary_path = summary_factory(tmp_path)
                    with self.assertRaises(PairedOutputWriteError) as raised:
                        write_evaluation_outputs(
                            self._zero_case_payload(),
                            output_path=output_path,
                            summary_path=summary_path,
                        )
                    message = str(raised.exception)
                    self.assertEqual(expected, message)
                    self.assertNotIn(tmp, message)
                    self.assertFalse(output_path.exists())
                    self.assertFalse(summary_path.exists())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_nested_target_rejection_preserves_existing_parent_file(self):
        for parent_label in ("JSON", "Markdown"):
            with self.subTest(parent_label=parent_label):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    parent_file = tmp_path / "existing-target"
                    parent_file.write_bytes(b"unchanged")
                    if parent_label == "JSON":
                        output_path = parent_file
                        summary_path = parent_file / "report.md"
                    else:
                        output_path = parent_file / "result.json"
                        summary_path = parent_file
                    with self.assertRaises(PairedOutputWriteError):
                        preflight_evaluation_output_targets(
                            output_path=output_path,
                            summary_path=summary_path,
                        )
                    self.assertEqual(b"unchanged", parent_file.read_bytes())
                    self.assertTrue(parent_file.is_file())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_non_directory_output_parent_component_is_rejected_safely(self):
        for label in ("JSON", "Markdown"):
            with self.subTest(label=label):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    blocked_parent = tmp_path / f"blocked-{label.lower()}"
                    blocked_parent.write_bytes(b"old-content")
                    json_path = (
                        blocked_parent / "result.json"
                        if label == "JSON"
                        else tmp_path / "new-json-parent" / "result.json"
                    )
                    summary_path = (
                        blocked_parent / "report.md"
                        if label == "Markdown"
                        else tmp_path / "new-markdown-parent" / "report.md"
                    )
                    with self.assertRaises(PairedOutputWriteError) as raised:
                        preflight_evaluation_output_targets(
                            output_path=json_path,
                            summary_path=summary_path,
                        )
                    message = str(raised.exception)
                    self.assertIn(
                        f"{label} output parent component must be a directory",
                        message,
                    )
                    self.assertIn(blocked_parent.name, message)
                    self.assertNotIn(tmp, message)
                    self.assertEqual(b"old-content", blocked_parent.read_bytes())
                    self.assertFalse((tmp_path / "new-json-parent").exists())
                    self.assertFalse((tmp_path / "new-markdown-parent").exists())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_cli_rejects_nested_and_non_directory_targets_before_evaluation(self):
        provenance = self._valid_source_provenance(
            provenance_capture_scope="case_path_entry"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            blocked_parent = tmp_path / "blocked-parent"
            blocked_parent.write_bytes(b"old")
            requests = (
                (
                    tmp_path / "nested-conflict.json",
                    tmp_path / "nested-conflict.json" / "report.md",
                    "nested below the JSON target",
                ),
                (
                    blocked_parent / "result.json",
                    tmp_path / "report-parent" / "report.md",
                    "blocked-parent",
                ),
            )
            for output_path, summary_path, expected in requests:
                with self.subTest(expected=expected):
                    argv = [
                        "eval_end_to_end_functional.py",
                        "--agent-brain-mode",
                        "llm_mock",
                        "--output",
                        str(output_path),
                        "--summary-output",
                        str(summary_path),
                    ]
                    stdout = io.StringIO()
                    with patch.object(
                        e2e_module,
                        "capture_source_provenance",
                        return_value=provenance,
                    ):
                        with patch.object(
                            e2e_module,
                            "load_case_bundle",
                            side_effect=AssertionError("case loading must not run"),
                        ):
                            with patch.object(
                                e2e_module,
                                "configure_agent_brain_mode",
                                side_effect=AssertionError("mock LLM must not configure"),
                            ):
                                with patch.object(
                                    e2e_module,
                                    "load_core_pipeline",
                                    side_effect=AssertionError("pipeline must not load"),
                                ):
                                    with patch.object(sys, "argv", argv):
                                        with contextlib.redirect_stdout(stdout):
                                            with self.assertRaisesRegex(
                                                PairedOutputWriteError,
                                                expected,
                                            ):
                                                e2e_module.main()
                    self.assertEqual("", stdout.getvalue())
                    self.assertFalse(output_path.exists())
                    self.assertFalse(summary_path.exists())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))
            self.assertEqual(b"old", blocked_parent.read_bytes())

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
            except (NotImplementedError, OSError):
                self.skipTest("symbolic links are not available")
            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "JSON target must not be a symbolic link: linked-result.json",
            ) as raised:
                write_evaluation_outputs(payload, output_path=link, summary_path=target)
            self.assertTrue(link.is_symlink())
            self.assertEqual("old payload", target.read_text(encoding="utf-8"))
            self.assertNotIn(tmp, str(raised.exception))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_json_directory_target_before_mkdir_and_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "not-a-file"
            summary_path = tmp_path / "new-summary-parent" / "report.md"
            json_path.mkdir()
            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "JSON target must be a regular file or absent: not-a-file",
            ) as raised:
                write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertNotIn(tmp, str(raised.exception))
            self.assertFalse(summary_path.parent.exists())
            self.assertFalse(summary_path.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_markdown_directory_target_before_mkdir_and_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "new-json-parent" / "result.json"
            summary_path = tmp_path / "not-a-file"
            summary_path.mkdir()
            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "Markdown target must be a regular file or absent: not-a-file",
            ) as raised:
                write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            self.assertNotIn(tmp, str(raised.exception))
            self.assertFalse(json_path.parent.exists())
            self.assertFalse(json_path.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_checks_target_types_before_reading_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "not-a-file"
            json_path.parent.mkdir()
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.mkdir()
            read_calls: list[Path] = []
            path_class = type(json_path)
            original_read_bytes = path_class.read_bytes

            def _read_bytes(path_self):
                read_calls.append(path_self)
                return original_read_bytes(path_self)

            with patch.object(path_class, "read_bytes", autospec=True, side_effect=_read_bytes):
                with self.assertRaisesRegex(
                    PairedOutputWriteError,
                    "Markdown target must be a regular file or absent: not-a-file",
                ):
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)

            self.assertEqual([], read_calls)
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_json_read_failure_is_preflight_error_with_cause(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            json_path.parent.mkdir()
            summary_path.parent.mkdir()
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.write_text("old summary", encoding="utf-8")
            path_class = type(json_path)
            original_read_bytes = path_class.read_bytes

            def _read_bytes(path_self):
                if path_self == json_path:
                    raise OSError("forced JSON unreadable")
                return original_read_bytes(path_self)

            with patch.object(path_class, "read_bytes", autospec=True, side_effect=_read_bytes):
                with self.assertRaises(PairedOutputWriteError) as raised:
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            message = str(raised.exception)
            self.assertIn("paired output preflight failed while reading JSON target result.json", message)
            self.assertNotIn("forced JSON unreadable", message)
            self.assertIn("forced JSON unreadable", str(raised.exception.__cause__))
            self.assertNotIn(tmp, message)
            self.assertIsInstance(raised.exception.__cause__, OSError)
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_markdown_read_failure_happens_before_json_parent_mkdir(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "new-json-parent" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            summary_path.parent.mkdir()
            summary_path.write_text("old summary", encoding="utf-8")
            path_class = type(summary_path)
            original_read_bytes = path_class.read_bytes

            def _read_bytes(path_self):
                if path_self == summary_path:
                    raise OSError("forced Markdown unreadable")
                return original_read_bytes(path_self)

            with patch.object(path_class, "read_bytes", autospec=True, side_effect=_read_bytes):
                with self.assertRaises(PairedOutputWriteError) as raised:
                    write_evaluation_outputs(payload, output_path=json_path, summary_path=summary_path)
            message = str(raised.exception)
            self.assertIn("paired output preflight failed while reading Markdown target report.md", message)
            self.assertNotIn("forced Markdown unreadable", message)
            self.assertIn("forced Markdown unreadable", str(raised.exception.__cause__))
            self.assertNotIn(tmp, message)
            self.assertIsInstance(raised.exception.__cause__, OSError)
            self.assertFalse(json_path.parent.exists())
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_symlink_to_regular_file_when_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target = tmp_path / "target.json"
            link = tmp_path / "linked-result.json"
            summary_path = tmp_path / "report.md"
            target.write_text('{"old": true}', encoding="utf-8")
            try:
                link.symlink_to(target)
            except (NotImplementedError, OSError):
                self.skipTest("symbolic links are not available")
            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "JSON target must not be a symbolic link: linked-result.json",
            ) as raised:
                write_evaluation_outputs(payload, output_path=link, summary_path=summary_path)
            self.assertTrue(link.is_symlink())
            self.assertEqual('{"old": true}', target.read_text(encoding="utf-8"))
            self.assertFalse(summary_path.exists())
            self.assertNotIn(tmp, str(raised.exception))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_symlink_to_directory_when_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target_dir = tmp_path / "target-dir"
            link = tmp_path / "linked-dir"
            summary_path = tmp_path / "new-summary-parent" / "report.md"
            target_dir.mkdir()
            try:
                link.symlink_to(target_dir, target_is_directory=True)
            except (NotImplementedError, OSError):
                self.skipTest("symbolic links are not available")
            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "JSON target must not be a symbolic link: linked-dir",
            ) as raised:
                write_evaluation_outputs(payload, output_path=link, summary_path=summary_path)
            self.assertTrue(link.is_symlink())
            self.assertTrue(target_dir.is_dir())
            self.assertFalse(summary_path.parent.exists())
            self.assertNotIn(tmp, str(raised.exception))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_dangling_symlink_when_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            link = tmp_path / "dangling-result.json"
            summary_path = tmp_path / "new-summary-parent" / "report.md"
            try:
                link.symlink_to(tmp_path / "missing-target.json")
            except (NotImplementedError, OSError):
                self.skipTest("symbolic links are not available")
            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "JSON target must not be a symbolic link: dangling-result.json",
            ) as raised:
                write_evaluation_outputs(payload, output_path=link, summary_path=summary_path)
            self.assertTrue(link.is_symlink())
            self.assertFalse(summary_path.parent.exists())
            self.assertNotIn(tmp, str(raised.exception))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_dangling_symlink_preflight_without_platform_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "dangling-result.json"
            summary_path = tmp_path / "new-summary-parent" / "report.md"
            path_class = type(json_path)
            original_is_symlink = path_class.is_symlink
            original_exists = path_class.exists
            original_is_file = path_class.is_file

            def _is_symlink(path_self):
                if path_self == json_path:
                    return True
                return original_is_symlink(path_self)

            def _exists(path_self):
                if path_self == json_path:
                    return False
                return original_exists(path_self)

            def _is_file(path_self):
                if path_self == json_path:
                    return False
                return original_is_file(path_self)

            with patch.object(path_class, "is_symlink", autospec=True, side_effect=_is_symlink):
                with patch.object(path_class, "exists", autospec=True, side_effect=_exists):
                    with patch.object(path_class, "is_file", autospec=True, side_effect=_is_file):
                        with self.assertRaisesRegex(
                            PairedOutputWriteError,
                            "JSON target must not be a symbolic link: dangling-result.json",
                        ):
                            write_evaluation_outputs(
                                payload,
                                output_path=json_path,
                                summary_path=summary_path,
                            )
            self.assertFalse(summary_path.parent.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_symlink_to_directory_preflight_without_platform_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "linked-dir"
            summary_path = tmp_path / "new-summary-parent" / "report.md"
            path_class = type(json_path)
            original_is_symlink = path_class.is_symlink
            original_exists = path_class.exists
            original_is_file = path_class.is_file

            def _is_symlink(path_self):
                if path_self == json_path:
                    return True
                return original_is_symlink(path_self)

            def _exists(path_self):
                if path_self == json_path:
                    return True
                return original_exists(path_self)

            def _is_file(path_self):
                if path_self == json_path:
                    return False
                return original_is_file(path_self)

            with patch.object(path_class, "is_symlink", autospec=True, side_effect=_is_symlink):
                with patch.object(path_class, "exists", autospec=True, side_effect=_exists):
                    with patch.object(path_class, "is_file", autospec=True, side_effect=_is_file):
                        with self.assertRaisesRegex(
                            PairedOutputWriteError,
                            "JSON target must not be a symbolic link: linked-dir",
                        ):
                            write_evaluation_outputs(
                                payload,
                                output_path=json_path,
                                summary_path=summary_path,
                            )
            self.assertFalse(summary_path.parent.exists())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_outputs_rejects_json_symlink_parent_before_any_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target_dir = tmp_path / "outside-json"
            linked_dir = tmp_path / "linked-json"
            summary_path = tmp_path / "markdown" / "report.md"
            target_dir.mkdir()
            summary_path.parent.mkdir()
            summary_path.write_text("old summary", encoding="utf-8")
            try:
                linked_dir.symlink_to(target_dir, target_is_directory=True)
            except (NotImplementedError, OSError):
                self.skipTest("directory symbolic links are not available")

            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "JSON output path must not traverse symbolic-link directories: linked-json",
            ) as raised:
                write_evaluation_outputs(
                    payload,
                    output_path=linked_dir / "result.json",
                    summary_path=summary_path,
                )

            self.assertTrue(linked_dir.is_symlink())
            self.assertEqual([], list(target_dir.iterdir()))
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))
            self.assertNotIn(tmp, str(raised.exception))

    def test_write_outputs_rejects_markdown_symlink_parent_before_any_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            target_dir = tmp_path / "outside-markdown"
            linked_dir = tmp_path / "linked-markdown"
            json_path = tmp_path / "json" / "result.json"
            target_dir.mkdir()
            json_path.parent.mkdir()
            json_path.write_text('{"old": true}', encoding="utf-8")
            try:
                linked_dir.symlink_to(target_dir, target_is_directory=True)
            except (NotImplementedError, OSError):
                self.skipTest("directory symbolic links are not available")

            with self.assertRaisesRegex(
                PairedOutputWriteError,
                "Markdown output path must not traverse symbolic-link directories: linked-markdown",
            ) as raised:
                write_evaluation_outputs(
                    payload,
                    output_path=json_path,
                    summary_path=linked_dir / "report.md",
                )

            self.assertTrue(linked_dir.is_symlink())
            self.assertEqual([], list(target_dir.iterdir()))
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))
            self.assertNotIn(tmp, str(raised.exception))

    def test_write_outputs_rejects_mocked_symlink_parent_without_platform_support(self):
        for label in ("JSON", "Markdown"):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                payload = self._zero_case_payload()
                linked_parent = tmp_path / f"linked-{label.lower()}"
                protected_path = tmp_path / "protected" / (
                    "result.json" if label == "JSON" else "report.md"
                )
                protected_path.parent.mkdir()
                protected_path.write_text("old", encoding="utf-8")
                candidate = linked_parent / (
                    "result.json" if label == "JSON" else "report.md"
                )
                output_path = candidate if label == "JSON" else protected_path
                summary_path = protected_path if label == "JSON" else candidate
                path_class = type(candidate)
                original_is_symlink = path_class.is_symlink

                def _is_symlink(path_self):
                    if path_self.name == linked_parent.name:
                        return True
                    return original_is_symlink(path_self)

                with patch.object(
                    path_class,
                    "is_symlink",
                    autospec=True,
                    side_effect=_is_symlink,
                ):
                    with self.assertRaisesRegex(
                        PairedOutputWriteError,
                        f"{label} output path must not traverse symbolic-link "
                        f"directories: {linked_parent.name}",
                    ) as raised:
                        write_evaluation_outputs(
                            payload,
                            output_path=output_path,
                            summary_path=summary_path,
                        )

                self.assertFalse(linked_parent.exists())
                self.assertEqual("old", protected_path.read_text(encoding="utf-8"))
                self.assertEqual([], list(tmp_path.rglob("*.tmp")))
                self.assertNotIn(tmp, str(raised.exception))

    def test_cli_rejects_same_target_without_success_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            target = tmp_path / "same-target.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    "scripts/evaluation/full_pipeline/eval_end_to_end_functional.py",
                    "--agent-brain-mode",
                    "deterministic",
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

    def test_write_outputs_reuses_read_only_preflight_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )
            self.assertFalse(json_path.parent.exists())
            self.assertFalse(summary_path.parent.exists())
            with patch.object(
                e2e_module,
                "preflight_evaluation_output_targets",
                side_effect=AssertionError("preflight must be reused"),
            ):
                write_evaluation_outputs(payload, preflight=preflight)
            self.assertTrue(json_path.is_file())
            self.assertTrue(summary_path.is_file())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_output_preflight_captures_existence_content_sha_and_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            previous = b'{"old":true}'
            json_path.write_bytes(previous)
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )

            self.assertTrue(preflight.output_snapshot.existed)
            self.assertEqual(previous, preflight.output_snapshot.content)
            self.assertEqual(
                hashlib.sha256(previous).hexdigest(),
                preflight.output_snapshot.sha256,
            )
            self.assertEqual(len(previous), preflight.output_snapshot.size_bytes)
            self.assertFalse(preflight.summary_snapshot.existed)
            self.assertIsNone(preflight.summary_snapshot.content)
            self.assertIsNone(preflight.summary_snapshot.sha256)
            self.assertIsNone(preflight.summary_snapshot.size_bytes)
            self.assertEqual(previous, preflight.previous_json)
            self.assertIsNone(preflight.previous_summary)

    def test_stale_output_snapshot_appearance_is_rejected_without_side_effects(self):
        for changed_label in ("JSON", "Markdown"):
            with self.subTest(changed_label=changed_label):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    json_path = tmp_path / "result.json"
                    summary_path = tmp_path / "report.md"
                    changed_path = json_path if changed_label == "JSON" else summary_path
                    other_path = summary_path if changed_label == "JSON" else json_path
                    preflight = preflight_evaluation_output_targets(
                        output_path=json_path,
                        summary_path=summary_path,
                    )
                    concurrent = b"concurrent"
                    changed_path.write_bytes(concurrent)

                    with self.assertRaisesRegex(
                        PairedOutputWriteError,
                        f"target appeared after preflight: {changed_label}",
                    ):
                        write_evaluation_outputs(
                            self._zero_case_payload(),
                            preflight=preflight,
                        )
                    self.assertEqual(concurrent, changed_path.read_bytes())
                    self.assertFalse(other_path.exists())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_stale_output_snapshot_disappearance_is_rejected_without_side_effects(self):
        for changed_label in ("JSON", "Markdown"):
            with self.subTest(changed_label=changed_label):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    json_path = tmp_path / "result.json"
                    summary_path = tmp_path / "report.md"
                    json_path.write_bytes(b"old-json")
                    summary_path.write_bytes(b"old-markdown")
                    changed_path = json_path if changed_label == "JSON" else summary_path
                    other_path = summary_path if changed_label == "JSON" else json_path
                    other_before = other_path.read_bytes()
                    preflight = preflight_evaluation_output_targets(
                        output_path=json_path,
                        summary_path=summary_path,
                    )
                    changed_path.unlink()

                    with self.assertRaisesRegex(
                        PairedOutputWriteError,
                        f"target disappeared after preflight: {changed_label}",
                    ):
                        write_evaluation_outputs(
                            self._zero_case_payload(),
                            preflight=preflight,
                        )
                    self.assertFalse(changed_path.exists())
                    self.assertEqual(other_before, other_path.read_bytes())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_stale_output_snapshot_same_size_content_change_is_rejected(self):
        for changed_label in ("JSON", "Markdown"):
            with self.subTest(changed_label=changed_label):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    json_path = tmp_path / "result.json"
                    summary_path = tmp_path / "report.md"
                    json_path.write_bytes(b"old-json")
                    summary_path.write_bytes(b"old-markdown")
                    changed_path = json_path if changed_label == "JSON" else summary_path
                    other_path = summary_path if changed_label == "JSON" else json_path
                    other_before = other_path.read_bytes()
                    old = changed_path.read_bytes()
                    preflight = preflight_evaluation_output_targets(
                        output_path=json_path,
                        summary_path=summary_path,
                    )
                    concurrent = bytes([old[0] ^ 1]) + old[1:]
                    self.assertEqual(len(old), len(concurrent))
                    changed_path.write_bytes(concurrent)

                    with self.assertRaisesRegex(
                        PairedOutputWriteError,
                        f"content changed after preflight: {changed_label}",
                    ):
                        write_evaluation_outputs(
                            self._zero_case_payload(),
                            preflight=preflight,
                        )
                    self.assertEqual(concurrent, changed_path.read_bytes())
                    self.assertEqual(other_before, other_path.read_bytes())
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_stale_output_snapshot_directory_change_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            json_path.write_bytes(b"old-json")
            summary_path.write_bytes(b"old-markdown")
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )
            json_path.unlink()
            json_path.mkdir()

            with self.assertRaises(PairedOutputWriteError):
                write_evaluation_outputs(
                    self._zero_case_payload(),
                    preflight=preflight,
                )
            self.assertTrue(json_path.is_dir())
            self.assertEqual(b"old-markdown", summary_path.read_bytes())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_output_snapshot_checks_run_before_temp_and_each_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "json" / "result.json"
            summary_path = tmp_path / "markdown" / "report.md"
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )
            with patch.object(
                e2e_module,
                "_revalidate_output_preflight",
                wraps=e2e_module._revalidate_output_preflight,
            ) as revalidate:
                with patch.object(
                    e2e_module,
                    "_assert_output_snapshot_unchanged",
                    wraps=e2e_module._assert_output_snapshot_unchanged,
                ) as snapshot_check:
                    write_evaluation_outputs(
                        self._zero_case_payload(),
                        preflight=preflight,
                    )
            self.assertEqual(3, revalidate.call_count)
            self.assertEqual(7, snapshot_check.call_count)
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_markdown_change_after_json_replace_is_rejected_and_json_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            json_path.write_bytes(b"old-json")
            summary_path.write_bytes(b"old-markdown")
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )
            original_replace = e2e_module._replace_file

            def _replace_then_mutate_markdown(source: Path, target: Path) -> None:
                original_replace(source, target)
                if target == json_path:
                    summary_path.write_bytes(b"concurrent-markdown")

            with patch.object(
                e2e_module,
                "_replace_file",
                side_effect=_replace_then_mutate_markdown,
            ):
                with self.assertRaisesRegex(
                    PairedOutputWriteError,
                    "content changed after preflight: Markdown",
                ):
                    write_evaluation_outputs(
                        self._zero_case_payload(),
                        preflight=preflight,
                    )
            self.assertEqual(b"old-json", json_path.read_bytes())
            self.assertEqual(b"concurrent-markdown", summary_path.read_bytes())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_rollback_conflict_preserves_concurrent_json_and_original_cause(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            json_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            json_path.write_bytes(b"old-json")
            summary_path.write_bytes(b"old-markdown")
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )
            original_replace = e2e_module._replace_file

            def _fail_markdown_after_json_change(source: Path, target: Path) -> None:
                if target == summary_path:
                    json_path.write_bytes(b"third-party-json")
                    raise OSError("forced markdown replace failure")
                original_replace(source, target)

            with patch.object(
                e2e_module,
                "_replace_file",
                side_effect=_fail_markdown_after_json_change,
            ):
                with self.assertRaises(PairedOutputWriteError) as raised:
                    write_evaluation_outputs(
                        self._zero_case_payload(),
                        preflight=preflight,
                    )

            message = str(raised.exception)
            self.assertIn("forced markdown replace failure", message)
            self.assertIn("JSON rollback conflict", message)
            self.assertIn("rollback incomplete", message)
            self.assertIn("concurrent modification preserved", message)
            self.assertIsInstance(raised.exception.__cause__, OSError)
            self.assertEqual(b"third-party-json", json_path.read_bytes())
            self.assertEqual(b"old-markdown", summary_path.read_bytes())
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_rejects_target_symlink_change_after_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = self._zero_case_payload()
            json_path = tmp_path / "result.json"
            summary_path = tmp_path / "report.md"
            json_path.write_text('{"old": true}', encoding="utf-8")
            summary_path.write_text("old summary", encoding="utf-8")
            preflight = preflight_evaluation_output_targets(
                output_path=json_path,
                summary_path=summary_path,
            )
            path_class = type(json_path)
            original_is_symlink = path_class.is_symlink

            def _is_symlink(path_self):
                if path_self == json_path:
                    return True
                return original_is_symlink(path_self)

            with patch.object(
                path_class, "is_symlink", autospec=True, side_effect=_is_symlink
            ):
                with self.assertRaises(PairedOutputWriteError):
                    write_evaluation_outputs(payload, preflight=preflight)
            self.assertEqual('{"old": true}', json_path.read_text(encoding="utf-8"))
            self.assertEqual("old summary", summary_path.read_text(encoding="utf-8"))
            self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_write_rejects_parent_or_identity_change_after_preflight(self):
        for change in ("parent", "identity"):
            with self.subTest(change=change):
                with tempfile.TemporaryDirectory() as tmp:
                    tmp_path = Path(tmp)
                    payload = self._zero_case_payload()
                    json_path = tmp_path / "result.json"
                    summary_path = tmp_path / "report.md"
                    json_path.write_text('{"old": true}', encoding="utf-8")
                    summary_path.write_text("old summary", encoding="utf-8")
                    preflight = preflight_evaluation_output_targets(
                        output_path=json_path,
                        summary_path=summary_path,
                    )
                    if change == "parent":
                        patcher = patch.object(
                            e2e_module,
                            "_assert_no_symlink_components",
                            side_effect=PairedOutputWriteError(
                                "JSON output path must not traverse symbolic-link directories: changed"
                            ),
                        )
                    else:
                        def _changed_identity(path, *, label):
                            if label == "JSON":
                                return preflight.resolved_output.with_name("changed.json")
                            return preflight.resolved_summary

                        patcher = patch.object(
                            e2e_module,
                            "_safe_resolved_identity",
                            side_effect=_changed_identity,
                        )
                    with patcher:
                        with self.assertRaises(PairedOutputWriteError):
                            write_evaluation_outputs(payload, preflight=preflight)
                    self.assertEqual(
                        '{"old": true}', json_path.read_text(encoding="utf-8")
                    )
                    self.assertEqual(
                        "old summary", summary_path.read_text(encoding="utf-8")
                    )
                    self.assertEqual([], list(tmp_path.rglob("*.tmp")))

    def test_paired_output_write_temp_failure_leaves_targets_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload = evaluate(
                [],
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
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
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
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
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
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
                source_provenance=self._valid_source_provenance(),
                max_cases=0,
                agent_brain_mode="deterministic",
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
                    "--agent-brain-mode",
                    "deterministic",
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
                    "--agent-brain-mode",
                    "deterministic",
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
        old_env = configure_agent_brain_mode("deterministic")
        try:
            cases = load_cases(DEFAULT_CASES, max_cases=1)
            payload = evaluate(
                cases,
                case_source=DEFAULT_CASES,
                case_file_sha256=sha256_file(DEFAULT_CASES),
                source_provenance=self._valid_source_provenance(),
                agent_brain_mode="deterministic",
                show_cases=False,
            )
        finally:
            restore_env(old_env)
        markdown = build_markdown_summary(payload)
        self.assertIn(str(payload["end_to_end_summary"]["normal_input_output_accuracy"]), markdown)
        self.assertIn(payload["case_source"], markdown)
        self.assertIn("engineering e2e", markdown.lower())

    def test_reproduction_docs_define_entry_count_and_excluded_scope(self):
        documents = (
            REPO_ROOT / "scripts/evaluation/full_pipeline/README.md",
            REPO_ROOT / "docs/en/evaluation/fireagent_bench/reproducibility.md",
            REPO_ROOT / "docs/zh-CN/05-评估与复现.md",
        )
        for path in documents:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertIn("git_status_entry_count", text)
                self.assertIn("git_visible_repository_state", text)
                self.assertIn("dirty_path_count", text)
                self.assertIn("single_read_case_bundle", text)
                self.assertIn("caller_supplied_preloaded_cases", text)
                self.assertRegex(text, r"oracle|Oracle")
                self.assertRegex(text, r"normcase")
                self.assertRegex(text, r"Windows")
                self.assertRegex(text, r"ancestor|祖先")
                self.assertRegex(text, r"case_id")
                for excluded_pattern in (
                    r"ignored files",
                    r"environment variables|环境变量",
                    r"databases|数据库",
                    r"caches|缓存",
                    r"operating system|操作系统",
                    r"hardware|硬件",
                ):
                    self.assertRegex(text, excluded_pattern)

    def test_ci_keeps_ubuntu_full_suite_and_adds_safe_windows_focused_job(self):
        workflow = (REPO_ROOT / ".github/workflows/python-tests.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("runs-on: ubuntu-latest", workflow)
        self.assertIn("python -m compileall src scripts tests", workflow)
        self.assertIn("python -m pytest tests -q", workflow)
        self.assertIn("windows-e2e-paths:", workflow)
        self.assertIn("runs-on: windows-latest", workflow)
        self.assertIn('SILICONFLOW_API_KEY: ""', workflow)
        self.assertIn('LLM_API_KEY: ""', workflow)
        self.assertIn('REAL_WORLD_EXECUTION_ALLOWED: "false"', workflow)
        self.assertIn(
            "python -m pytest tests/evaluation/test_end_to_end_functional_eval.py -q",
            workflow,
        )
        self.assertNotIn("--require-clean-start", workflow)


if __name__ == "__main__":
    unittest.main()
