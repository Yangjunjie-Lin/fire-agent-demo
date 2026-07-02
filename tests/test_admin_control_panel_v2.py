from __future__ import annotations

import importlib.util
import inspect
import io
import json
import py_compile
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
ADMIN_SCRIPT_PATH = REPO_ROOT / "scripts" / "admin" / "01_admin_control_panel_v2.py"
PROCESSED_DATA_DIR = REPO_ROOT / "data" / "processed"


FAKE_CONTEXT = {
    "stage": "integrated_prototype_walkthrough_v1",
    "research_demo_only": True,
    "real_world_execution_allowed": False,
    "safe_by_default": True,
    "scenario_input": "购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
    "structured_incident": {"incident_type": "fire", "location": "shopping_mall"},
    "matched_rules": [{"rule_id": "rule-001"}],
    "evidence_results": [{"chunk_id": "evidence-001"}],
    "dynamic_state_results": {"tool_results": {"occupancy": {"status": "mock"}}},
    "risk_assessment": {"risk_level": "high", "decision_gate": "requires_human_confirmation"},
    "agent_output": {"candidate_actions": [{"action_id": "act-001"}], "blocked_actions": []},
    "evidence_bundles": [{"bundle_id": "bundle-001"}],
    "citation_audit": {"citation_coverage": 1.0},
    "safety_result": {"status": "requires_human_confirmation"},
    "hitl_result": {"status": "awaiting_human_confirmation"},
    "deterministic_final_response": {
        "final_status": "awaiting_human_confirmation",
        "final_response_allowed": False,
    },
    "final_display": {
        "source": "deterministic_final_response",
        "fallback_used": True,
        "display_text": "Demo-only response pending HITL confirmation.",
    },
    "run_summary": {
        "status": "completed",
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "allow_llm": False,
        "allow_persist_supported": False,
        "processed_assets_modified": False,
        "automatic_ingestion_performed": False,
        "hitl_status": "awaiting_human_confirmation",
        "final_status": "awaiting_human_confirmation",
        "final_response_allowed": False,
        "evidence_bundle_count": 1,
    },
}


def load_admin_module():
    spec = importlib.util.spec_from_file_location("admin_control_panel_v2", ADMIN_SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def processed_snapshot() -> dict[str, tuple[int, int]]:
    if not PROCESSED_DATA_DIR.exists():
        return {}

    snapshot: dict[str, tuple[int, int]] = {}
    for path in PROCESSED_DATA_DIR.rglob("*"):
        if path.is_file():
            stat = path.stat()
            snapshot[str(path.relative_to(REPO_ROOT))] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


class TestAdminControlPanelV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ADMIN_SCRIPT_PATH.exists():
            raise unittest.SkipTest("Admin control panel v2 script is not present yet.")
        cls.module = load_admin_module()

    def setUp(self):
        self.module = load_admin_module()

    def create_fake_app(self, tmpdir: str, *, write_runtime_records: bool = True):
        return self.module.create_app(
            "Junjie",
            "demo-admin",
            runtime_dir=Path(tmpdir),
            write_runtime_records=write_runtime_records,
        )

    def test_admin_script_exists_and_compiles(self):
        self.assertTrue(ADMIN_SCRIPT_PATH.is_file())
        py_compile.compile(str(ADMIN_SCRIPT_PATH), doraise=True)

    def test_demo_login_success_and_failure(self):
        ok = self.module.create_demo_session("Junjie", "demo-admin")
        bad = self.module.create_demo_session("Junjie", "wrong-password")

        self.assertTrue(ok.authenticated)
        self.assertFalse(bad.authenticated)
        self.assertTrue(ok.demo_mode)
        self.assertFalse(ok.real_world_execution_allowed)
        self.assertFalse(ok.allow_llm)
        self.assertFalse(ok.allow_persist)

    def test_create_app_owns_latest_state_and_writes_login_audit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir)

            self.assertIsInstance(app, self.module.PrototypeAdminApp)
            self.assertIsNone(app.latest_scenario)
            self.assertIsNone(app.latest_context)
            self.assertIsNone(app.latest_record)
            self.assertEqual(len(app.audit_records), 1)
            self.assertEqual(app.audit_records[0].action, "demo_operator_login")

            rows = app.read_audit_log()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["action"], "demo_operator_login")
            self.assertEqual(rows[0]["result"], "authenticated")

    def test_create_app_rejects_invalid_password_after_login_audit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(PermissionError):
                self.module.create_app(
                    "Junjie",
                    "wrong-password",
                    runtime_dir=Path(tmpdir),
                    write_runtime_records=True,
                )

            rows = self.module.read_jsonl(Path(tmpdir) / "admin_audit_log.jsonl")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["action"], "demo_operator_login")
            self.assertEqual(rows[0]["result"], "rejected")

    def test_app_new_incident_stores_scenario_and_writes_audit(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir)
            result = app.new_incident("shopping mall electrical room fire")

            self.assertEqual(result["status"], "accepted")
            self.assertEqual(app.latest_scenario, "shopping mall electrical room fire")
            self.assertIsNone(app.latest_context)
            self.assertIsNone(app.latest_record)
            self.assertIn("new_incident_input", {record.action for record in app.audit_records})
            self.assertIn("new_incident_input", {row["action"] for row in app.read_audit_log()})

    def test_app_new_incident_rejects_empty_scenario(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            with self.assertRaisesRegex(ValueError, "Scenario text cannot be empty"):
                app.new_incident("   ")

    def test_app_run_integrated_disables_llm_and_stores_latest_context(self):
        calls: list[dict[str, object]] = []

        class FakeIntegratedModule:
            def run_integrated_walkthrough(self, **kwargs):
                calls.append(kwargs)
                return dict(FAKE_CONTEXT)

        self.module.load_integrated_walkthrough_module = lambda: FakeIntegratedModule()

        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            context = app.run_integrated()

            self.assertEqual(context["stage"], "integrated_prototype_walkthrough_v1")
            self.assertIs(app.latest_context, context)
            self.assertEqual(calls[0]["scenario"], "shopping mall electrical room fire")
            self.assertIs(calls[0]["allow_llm"], False)
            self.assertIs(calls[0]["simulate_human_approval"], False)
            self.assertIs(calls[0]["full_json"], True)
            self.assertNotIn(
                "simulate_human_approval",
                inspect.signature(self.module.run_integrated_for_admin).parameters,
            )

    def test_app_review_hitl_approved_preserves_boundary_note(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            record = app.review_hitl("approved")

            self.assertEqual(record.status, "approved")
            self.assertIs(app.latest_record, record)
            self.assertEqual(record.approval_boundary, self.module.DEMO_APPROVAL_BOUNDARY)
            self.assertEqual(record.hitl_status, "awaiting_human_confirmation")
            self.assertFalse(record.final_response_allowed)
            self.assertIn("review_hitl_gate", {item.action for item in app.audit_records})

    def test_app_review_hitl_rejects_invalid_choice_without_record(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)

            with self.assertRaisesRegex(ValueError, "review_choice must be approved"):
                app.review_hitl("yes")
            self.assertIsNone(app.latest_record)

    def test_interactive_review_invalid_choice_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.latest_scenario = "shopping mall electrical room fire"
            app.latest_context = dict(FAKE_CONTEXT)
            inputs = iter(["Junjie", "1.3", "yes", "5"])

            def fake_input(prompt=""):
                return next(inputs)

            buffer = io.StringIO()
            with (
                patch.object(self.module, "create_app", return_value=app),
                patch.object(self.module.getpass, "getpass", return_value="demo-admin"),
                patch("builtins.input", side_effect=fake_input),
                redirect_stdout(buffer),
            ):
                self.module.run_interactive()

            output = buffer.getvalue()
            self.assertIn("review_choice must be approved", output)
            self.assertIn("Exiting Prototype Admin Control Panel v2.0.", output)
            self.assertIsNone(app.latest_record)

    def test_app_save_incident_writes_only_runtime_jsonl_records(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            before = processed_snapshot()
            app = self.create_fake_app(tmpdir)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            app.review_hitl("approved")
            result = app.save_incident()
            after = processed_snapshot()

            self.assertEqual(before, after)
            self.assertTrue(result["runtime_records_written"])
            self.assertFalse(result["processed_assets_modified"])
            self.assertTrue((Path(tmpdir) / "admin_incidents.jsonl").is_file())
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertEqual(
                {path.name for path in Path(tmpdir).iterdir()},
                {"admin_incidents.jsonl", "admin_audit_log.jsonl"},
            )

    def test_app_show_context_returns_structured_snapshot(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            app.review_hitl("pending")
            snapshot = app.show_context()

            self.assertIsInstance(snapshot, dict)
            self.assertEqual(snapshot["risk_assessment"]["risk_level"], "high")
            self.assertIn("final_display", snapshot)
            self.assertIn("incident_context_browser", {item.action for item in app.audit_records})

    def test_app_show_context_after_run_before_review(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            snapshot = app.show_context()

            self.assertIsInstance(snapshot, dict)
            self.assertIsNone(app.latest_record)
            self.assertEqual(snapshot["risk_assessment"]["risk_level"], "high")
            self.assertEqual(app.audit_records[-1].target_type, "prototype_run_context")

    def test_app_preview_offline_is_preview_only(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            preview = app.preview_offline()

            self.assertEqual(preview["status"], "preview_only")
            self.assertFalse(preview["crawler_started"])
            self.assertFalse(preview["scheduler_started"])
            self.assertFalse(preview["automatic_ingestion_performed"])
            self.assertFalse(preview["processed_assets_modified"])

    def test_app_preview_evaluation_is_preview_only(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            preview = app.preview_evaluation()

            self.assertEqual(preview["status"], "preview_only")
            self.assertIn("scenario_matrix", preview["capabilities"])
            self.assertIn("ablation_experiment_preview", preview["capabilities"])
            self.assertFalse(preview["allow_llm"])
            self.assertFalse(preview["allow_persist"])
            self.assertFalse(preview["automatic_ingestion_performed"])
            self.assertFalse(preview["experiment_database_written"])
            self.assertFalse(preview["report_directory_database_created"])

    def test_app_read_logs_reads_runtime_jsonl(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            app.review_hitl("pending")
            app.save_incident()

            audit_rows = app.read_audit_log(limit=2)
            incident_rows = app.read_incident_log(limit=20)

            self.assertEqual(len(audit_rows), 2)
            self.assertEqual(len(incident_rows), 1)
            self.assertEqual(incident_rows[0]["status"], "pending_approval")

    def test_online_lifecycle_writes_runtime_records_only(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        original_create_app = self.module.create_app
        create_calls = []

        def spy_create_app(operator_name, admin_password, runtime_dir, write_runtime_records):
            create_calls.append(
                {
                    "operator_name": operator_name,
                    "admin_password": admin_password,
                    "runtime_dir": runtime_dir,
                    "write_runtime_records": write_runtime_records,
                }
            )
            return original_create_app(
                operator_name,
                admin_password,
                runtime_dir=runtime_dir,
                write_runtime_records=write_runtime_records,
            )

        self.module.create_app = spy_create_app

        with tempfile.TemporaryDirectory() as tmpdir:
            before = processed_snapshot()
            result = self.module.run_online_lifecycle(
                operator_name="Junjie",
                admin_password="demo-admin",
                scenario_text="购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
                review_choice="pending",
                runtime_dir=Path(tmpdir),
                write_runtime_records=True,
            )
            after = processed_snapshot()

            self.assertEqual(before, after)
            self.assertTrue((Path(tmpdir) / "admin_incidents.jsonl").is_file())
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertTrue(result.runtime_records_written)
            self.assertFalse(result.real_world_execution_allowed)
            self.assertFalse(result.allow_llm)
            self.assertFalse(result.allow_persist)
            self.assertFalse(result.automatic_ingestion_performed)
            self.assertFalse(result.processed_assets_modified)
            self.assertEqual(create_calls[0]["runtime_dir"], Path(tmpdir))
            self.assertTrue(create_calls[0]["write_runtime_records"])

    def test_incident_record_contains_required_fields_and_boundary(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)

        with tempfile.TemporaryDirectory() as tmpdir:
            result = self.module.run_online_lifecycle(
                operator_name="Junjie",
                admin_password="demo-admin",
                scenario_text="shopping mall electrical room fire",
                review_choice="approved",
                runtime_dir=Path(tmpdir),
                write_runtime_records=True,
            )
            record = result.incident_record

            self.assertEqual(record["status"], "approved")
            self.assertEqual(record["risk_level"], "high")
            self.assertEqual(record["evidence_bundle_count"], 1)
            self.assertIn("run_summary", record)
            self.assertIn("context_snapshot", record)
            self.assertIn("不授权任何真实世界应急执行", record["approval_boundary"])
            self.assertFalse(record["real_world_execution_allowed"])
            self.assertFalse(record["allow_llm"])
            self.assertFalse(record["allow_persist"])
            self.assertFalse(record["automatic_ingestion_performed"])
            self.assertFalse(record["processed_assets_modified"])

    def test_approved_workflow_print_explains_underlying_hitl_remains_awaiting(self):
        session = self.module.create_demo_session("Junjie", "demo-admin")
        record = self.module.build_incident_record(
            session=session,
            scenario_text="shopping mall electrical room fire",
            context=dict(FAKE_CONTEXT),
            review_choice="approved",
        )

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.module.print_review_result(record)
        output = buffer.getvalue()

        self.assertIn("Demo workflow state: approved", output)
        self.assertIn("admin workflow state only", output)
        self.assertIn("underlying integrated HITL result remains awaiting_human_confirmation", output)
        self.assertIn("v2.0 admin workflow", output)
        self.assertNotIn("simulated confirmations", output)
        self.assertIn("只更新 admin workflow 状态", output)

    def test_audit_log_schema_matches_v2_requirement(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)

        with tempfile.TemporaryDirectory() as tmpdir:
            self.module.run_online_lifecycle(
                operator_name="Junjie",
                admin_password="demo-admin",
                scenario_text="shopping mall electrical room fire",
                review_choice="rejected",
                runtime_dir=Path(tmpdir),
                write_runtime_records=True,
            )
            rows = [
                json.loads(line)
                for line in (Path(tmpdir) / "admin_audit_log.jsonl").read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]

            self.assertGreaterEqual(len(rows), 5)
            required = {
                "audit_id",
                "timestamp",
                "operator_name",
                "session_id",
                "action",
                "target_type",
                "target_id",
                "result",
                "demo_mode",
                "real_world_execution_allowed",
                "details",
            }
            self.assertTrue(required.issubset(rows[0].keys()))
            self.assertIn("review_hitl_gate", {row["action"] for row in rows})
            self.assertTrue(all(row["real_world_execution_allowed"] is False for row in rows))

    def test_no_runtime_write_preview_mode(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)

        with tempfile.TemporaryDirectory() as tmpdir:
            result = self.module.run_online_lifecycle(
                operator_name="Junjie",
                admin_password="demo-admin",
                scenario_text="shopping mall electrical room fire",
                review_choice="save_pending",
                runtime_dir=Path(tmpdir),
                write_runtime_records=False,
            )

            self.assertFalse(result.runtime_records_written)
            self.assertFalse((Path(tmpdir) / "admin_incidents.jsonl").exists())
            self.assertFalse((Path(tmpdir) / "admin_audit_log.jsonl").exists())

    def test_version_details_separate_implemented_and_deferred_scope(self):
        details = self.module.build_version_details()

        self.assertEqual(details["admin_panel_version"], "v2.0-online-lifecycle")
        self.assertIn("login/session", details["implemented_scope"])
        self.assertIn("source registry", details["deferred_scope"])
        self.assertFalse(details["real_world_execution_allowed"])
        self.assertFalse(details["allow_llm"])
        self.assertFalse(details["allow_persist"])
        self.assertFalse(details["processed_assets_modified"])

    def test_admin_script_does_not_use_subprocess_or_server(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertNotIn("import subprocess", text)
        self.assertNotIn("subprocess.run", text)
        self.assertNotIn("subprocess.Popen", text)
        self.assertNotIn("FastAPI", text)
        self.assertNotIn("uvicorn", text)
        self.assertNotIn("APScheduler", text)
        self.assertNotIn("GraphDatabase", text)
        self.assertNotIn("chromadb", text)
        self.assertNotIn("faiss", text)
        self.assertNotIn("paho.mqtt", text)
        self.assertIn("data", text)
        self.assertIn("runtime", text)


if __name__ == "__main__":
    unittest.main()
