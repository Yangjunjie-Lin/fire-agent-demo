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
CROSS_MODULE_LINK_ADAPTER_PATH = (
    REPO_ROOT / "src" / "fire_agent_demo" / "admin" / "cross_module_link_adapter.py"
)
DATA_BROWSER_ADAPTER_PATH = REPO_ROOT / "src" / "fire_agent_demo" / "admin" / "data_browser_adapter.py"
EVALUATION_ADAPTER_PATH = REPO_ROOT / "src" / "fire_agent_demo" / "admin" / "evaluation_adapter.py"
OFFLINE_KNOWLEDGE_ADAPTER_PATH = (
    REPO_ROOT / "src" / "fire_agent_demo" / "admin" / "offline_knowledge_adapter.py"
)
VERSIONED_EVALUATION_SUMMARY_ADAPTER_PATH = (
    REPO_ROOT / "src" / "fire_agent_demo" / "admin" / "versioned_evaluation_summary_adapter.py"
)
FULL_SYSTEM_WALKTHROUGH_ADAPTER_PATH = (
    REPO_ROOT / "src" / "fire_agent_demo" / "admin" / "full_system_walkthrough_adapter.py"
)
RAW_DATA_DIR = REPO_ROOT / "data" / "raw"
INTERIM_DATA_DIR = REPO_ROOT / "data" / "interim"
PROCESSED_DATA_DIR = REPO_ROOT / "data" / "processed"
EXPECTED_CAPABILITIES = {
    "admin_control_plane",
    "online_incident_flow",
    "runtime_store_audit",
    "data_browser",
    "offline_knowledge_flow",
    "evaluation_ablation",
    "full_system_walkthrough",
    "llm_briefing",
    "safety_hitl_boundary",
    "real_world_execution",
}
REQUIRED_CAPABILITY_FIELDS = {
    "capability_id",
    "display_name",
    "status",
    "mode",
    "reason",
    "operation_risk",
    "enabled_by_default",
    "enabled_in_current_run",
    "executed_in_current_run",
    "writes_runtime",
    "writes_processed_assets",
    "research_demo_only",
    "real_world_execution_allowed",
    "allow_llm",
    "allow_persist",
    "automatic_ingestion_performed",
    "processed_assets_modified",
    "depends_on",
    "feeds_into",
    "integration_phase",
    "notes",
}
REQUIRED_RESULT_FIELDS = {
    "capability_id",
    "stage",
    "status",
    "mode",
    "reason",
    "operation_risk",
    "enabled_in_current_run",
    "executed_in_current_run",
    "research_demo_only",
    "real_world_execution_allowed",
    "allow_llm",
    "allow_persist",
    "automatic_ingestion_performed",
    "processed_assets_modified",
    "writes_runtime",
    "writes_processed_assets",
    "runtime_records_written",
    "summary",
    "warnings",
}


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


def load_cross_module_link_adapter_module():
    spec = importlib.util.spec_from_file_location("cross_module_link_adapter", CROSS_MODULE_LINK_ADAPTER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_data_browser_adapter_module():
    spec = importlib.util.spec_from_file_location("data_browser_adapter", DATA_BROWSER_ADAPTER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_evaluation_adapter_module():
    spec = importlib.util.spec_from_file_location("evaluation_adapter", EVALUATION_ADAPTER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_offline_knowledge_adapter_module():
    spec = importlib.util.spec_from_file_location("offline_knowledge_adapter", OFFLINE_KNOWLEDGE_ADAPTER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_versioned_evaluation_summary_adapter_module():
    spec = importlib.util.spec_from_file_location(
        "versioned_evaluation_summary_adapter",
        VERSIONED_EVALUATION_SUMMARY_ADAPTER_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_full_system_walkthrough_adapter_module():
    spec = importlib.util.spec_from_file_location(
        "full_system_walkthrough_adapter",
        FULL_SYSTEM_WALKTHROUGH_ADAPTER_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def data_asset_snapshot() -> dict[str, tuple[int, int]]:
    snapshot: dict[str, tuple[int, int]] = {}
    for data_dir in (RAW_DATA_DIR, INTERIM_DATA_DIR, PROCESSED_DATA_DIR):
        if not data_dir.exists():
            continue
        for path in data_dir.rglob("*"):
            if path.is_file():
                stat = path.stat()
                snapshot[str(path.relative_to(REPO_ROOT))] = (stat.st_size, stat.st_mtime_ns)
    return snapshot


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
        cls.cross_module_link_adapter = load_cross_module_link_adapter_module()
        cls.adapter = load_data_browser_adapter_module()
        cls.evaluation_adapter = load_evaluation_adapter_module()
        cls.offline_adapter = load_offline_knowledge_adapter_module()
        cls.versioned_summary_adapter = load_versioned_evaluation_summary_adapter_module()
        cls.full_system_adapter = load_full_system_walkthrough_adapter_module()

    def setUp(self):
        self.module = load_admin_module()
        self.cross_module_link_adapter = load_cross_module_link_adapter_module()
        self.adapter = load_data_browser_adapter_module()
        self.evaluation_adapter = load_evaluation_adapter_module()
        self.offline_adapter = load_offline_knowledge_adapter_module()
        self.versioned_summary_adapter = load_versioned_evaluation_summary_adapter_module()
        self.full_system_adapter = load_full_system_walkthrough_adapter_module()

    def create_fake_app(self, tmpdir: str, *, write_runtime_records: bool = True):
        return self.module.create_app(
            "Junjie",
            "demo-admin",
            runtime_dir=Path(tmpdir),
            write_runtime_records=write_runtime_records,
        )

    def fake_session_summary(self) -> dict[str, object]:
        return {
            "operator_name": "Junjie",
            "session_id": "admin-session-test",
            "authenticated": True,
            "demo_mode": True,
            "research_demo_only": True,
            "real_world_execution_allowed": False,
        }

    def fake_data_asset_summary(self) -> dict[str, object]:
        groups = {
            asset_group: {
                "asset_group": asset_group,
                "path": f"data/{asset_group}",
                "exists": True,
                "file_count": 1,
                "directory_count": 0,
                "total_size_kb": 1,
                "sample_files": [],
                "last_modified": None,
                "jsonl_record_count": 0,
                "top_level_schema_preview": None,
                "warnings": [],
            }
            for asset_group in {
                "runtime",
                "raw",
                "interim",
                "processed",
                "processed_4a_cag_rules",
                "processed_4b_fire_kg_graphrag",
                "processed_4c_dynamic_tools",
            }
        }
        return {
            "stage": "admin_data_browser_readonly_adapter_v1",
            "read_only": True,
            "asset_groups": groups,
            "asset_group_order": list(groups),
            "warnings": [],
        }

    def fake_offline_dry_run_summary(self) -> dict[str, object]:
        return {
            "stage": "admin_offline_knowledge_dryrun_adapter_v1",
            "dry_run_only": True,
            "read_only": True,
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "allow_llm": False,
            "allow_persist": False,
            "crawler_started": False,
            "scheduler_started": False,
            "external_network_called": False,
            "refresh_executed": False,
            "automatic_ingestion_performed": False,
            "raw_assets_modified": False,
            "interim_assets_modified": False,
            "processed_assets_modified": False,
            "source_registry_preview": {
                "source_categories": [
                    {
                        "category_id": "regulations",
                        "automatic_ingestion_allowed": False,
                        "human_review_required": True,
                    },
                    {
                        "category_id": "accident_cases",
                        "automatic_ingestion_allowed": False,
                        "human_review_required": True,
                    },
                    {
                        "category_id": "sop_guidance",
                        "automatic_ingestion_allowed": False,
                        "human_review_required": True,
                    },
                ],
            },
            "asset_readiness_summary": {
                "data/raw": {
                    "path": "data/raw",
                    "exists": True,
                    "sample_files": ["FULL_FILE_LIST_SECRET"],
                    "schema_preview": "SCHEMA_PREVIEW_SECRET",
                },
                "data/interim/entity_candidates": {
                    "path": "data/interim/entity_candidates",
                    "exists": False,
                },
                "data/processed": {
                    "path": "data/processed",
                    "exists": True,
                    "content_preview": "RAW_FILE_CONTENT_SECRET",
                },
            },
            "pipeline_stage_preview": {
                "pipeline_executed": False,
                "stages": [
                    {
                        "stage_id": "source_discovery",
                        "execution_allowed_in_phase_4": False,
                        "writes_assets": False,
                        "human_review_required": True,
                    },
                    {
                        "stage_id": "rule_asset_update",
                        "execution_allowed_in_phase_4": False,
                        "writes_assets": True,
                        "human_review_required": True,
                    },
                    {
                        "stage_id": "kg_evidence_update",
                        "execution_allowed_in_phase_4": False,
                        "writes_assets": True,
                        "human_review_required": True,
                    },
                ],
            },
            "review_gates": [
                {
                    "gate_id": "source_review_required",
                    "status": "not_requested",
                    "automatic_approval_allowed": False,
                },
                {
                    "gate_id": "processed_asset_write_review_required",
                    "status": "not_requested",
                    "automatic_approval_allowed": False,
                },
            ],
            "deferred_scope": ["real_offline_refresh_execution", "crawler_or_scheduler_start"],
            "warnings": [],
        }

    def fake_versioned_evaluation_inputs(self):
        evaluation_preview = self.evaluation_adapter.build_evaluation_preview(REPO_ROOT)
        online_link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=FAKE_CONTEXT["scenario_input"],
            latest_context=dict(FAKE_CONTEXT),
            latest_record=None,
        )
        offline_link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=self.fake_offline_dry_run_summary(),
        )
        return evaluation_preview, online_link, offline_link

    def fake_full_system_inputs(self) -> dict[str, object]:
        data_summary = self.fake_data_asset_summary()
        data_summary["cross_module_links"] = {
            "online_incident_flow": {
                "stage": "admin_online_data_browser_link_v1",
                "link_status": "context_available",
            },
            "offline_knowledge_flow": {
                "stage": "admin_offline_data_browser_link_v1",
                "link_status": "dry_run_summary_available",
            },
        }
        data_browser_result = {
            "stage": "admin_data_browser_readonly_v1",
            "status": "completed",
            "mode": "read_only",
            "summary": data_summary,
        }

        offline_knowledge_result = {
            "stage": "admin_offline_knowledge_dryrun_v1",
            "status": "preview_only",
            "mode": "dry_run",
            "summary": self.fake_offline_dry_run_summary(),
        }

        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()
        evaluation_preview = dict(evaluation_preview)
        evaluation_preview["cross_module_links"] = {
            "online_incident_flow": online_link,
            "offline_knowledge_flow": offline_link,
        }
        evaluation_preview["versioned_evaluation_summary"] = (
            self.versioned_summary_adapter.build_versioned_evaluation_summary(
                evaluation_preview=evaluation_preview,
                online_evaluation_link=online_link,
                offline_evaluation_link=offline_link,
            )
        )
        evaluation_result = {
            "stage": "admin_evaluation_preview_v1",
            "status": "preview_only",
            "mode": "preview",
            "summary": evaluation_preview,
        }

        hitl_record = {
            "status": "pending_approval",
            "hitl_status": "awaiting_human_confirmation",
            "final_status": "awaiting_human_confirmation",
            "final_response_allowed": False,
            "approval_boundary": "demo boundary",
            "real_world_execution_allowed": False,
        }
        return {
            "scenario_text": FAKE_CONTEXT["scenario_input"],
            "online_result": dict(FAKE_CONTEXT),
            "hitl_record": hitl_record,
            "data_browser_result": data_browser_result,
            "offline_knowledge_result": offline_knowledge_result,
            "evaluation_result": evaluation_result,
        }

    def test_admin_script_exists_and_compiles(self):
        self.assertTrue(ADMIN_SCRIPT_PATH.is_file())
        py_compile.compile(str(ADMIN_SCRIPT_PATH), doraise=True)
        self.assertTrue(CROSS_MODULE_LINK_ADAPTER_PATH.is_file())
        py_compile.compile(str(CROSS_MODULE_LINK_ADAPTER_PATH), doraise=True)
        self.assertTrue(EVALUATION_ADAPTER_PATH.is_file())
        py_compile.compile(str(EVALUATION_ADAPTER_PATH), doraise=True)
        self.assertTrue(OFFLINE_KNOWLEDGE_ADAPTER_PATH.is_file())
        py_compile.compile(str(OFFLINE_KNOWLEDGE_ADAPTER_PATH), doraise=True)
        self.assertTrue(VERSIONED_EVALUATION_SUMMARY_ADAPTER_PATH.is_file())
        py_compile.compile(str(VERSIONED_EVALUATION_SUMMARY_ADAPTER_PATH), doraise=True)
        self.assertTrue(FULL_SYSTEM_WALKTHROUGH_ADAPTER_PATH.is_file())
        py_compile.compile(str(FULL_SYSTEM_WALKTHROUGH_ADAPTER_PATH), doraise=True)

    def test_build_online_data_browser_link_no_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=None,
                latest_context=None,
                latest_record=None,
            )

        self.assertEqual(link["stage"], "admin_online_data_browser_link_v1")
        self.assertEqual(link["link_status"], "no_online_context")
        self.assertTrue(link["read_only"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["allow_llm"])
        self.assertFalse(link["allow_persist"])
        self.assertFalse(link["processed_assets_modified"])
        self.assertFalse(link["runtime_records_modified"])
        self.assertFalse(link["latest_scenario_summary"]["available"])
        self.assertFalse(link["latest_context_summary"]["available"])
        self.assertFalse(link["latest_record_summary"]["available"])
        self.assertFalse(link["runtime_reference_summary"]["audit_log_exists"])
        self.assertFalse(link["runtime_reference_summary"]["incident_log_exists"])

    def test_build_online_data_browser_link_with_scenario_only(self):
        scenario = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" * 10
        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=scenario,
                latest_context=None,
                latest_record=None,
            )

        scenario_summary = link["latest_scenario_summary"]
        self.assertEqual(link["link_status"], "scenario_input_available")
        self.assertTrue(scenario_summary["available"])
        self.assertEqual(scenario_summary["scenario_length"], len(scenario))
        self.assertTrue(scenario_summary["truncated"])
        self.assertLessEqual(len(scenario_summary["scenario_preview"]), 120)
        self.assertNotEqual(scenario_summary["scenario_preview"], scenario)

    def test_build_online_data_browser_link_does_not_dump_short_scenario(self):
        scenario = "电气间起火"
        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=scenario,
                latest_context=None,
                latest_record=None,
            )

        scenario_summary = link["latest_scenario_summary"]
        self.assertTrue(scenario_summary["available"])
        self.assertTrue(scenario_summary["truncated"])
        self.assertNotEqual(scenario_summary["scenario_preview"], scenario)
        self.assertNotIn(scenario, json.dumps(link, ensure_ascii=False))

    def test_build_online_data_browser_link_with_latest_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=FAKE_CONTEXT["scenario_input"],
                latest_context=dict(FAKE_CONTEXT),
                latest_record=None,
            )

        context_summary = link["latest_context_summary"]
        self.assertEqual(link["link_status"], "context_available")
        self.assertTrue(context_summary["available"])
        self.assertEqual(context_summary["stage"], "integrated_prototype_walkthrough_v1")
        self.assertEqual(context_summary["risk_level"], "high")
        self.assertEqual(context_summary["hitl_status"], "awaiting_human_confirmation")
        self.assertEqual(context_summary["final_status"], "awaiting_human_confirmation")
        self.assertFalse(context_summary["final_response_allowed"])
        self.assertEqual(context_summary["matched_rule_count"], 1)
        self.assertEqual(context_summary["evidence_result_count"], 1)
        self.assertEqual(context_summary["evidence_bundle_count"], 1)
        self.assertEqual(context_summary["candidate_action_count"], 1)
        self.assertEqual(context_summary["blocked_action_count"], 0)
        self.assertEqual(context_summary["citation_coverage"], 1.0)
        self.assertTrue(context_summary["dynamic_state_present"])

    def test_build_online_data_browser_link_with_empty_context_keeps_status_consistent(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario="shopping mall fire",
                latest_context={},
                latest_record=None,
            )

        context_summary = link["latest_context_summary"]
        self.assertEqual(link["link_status"], "context_available")
        self.assertTrue(context_summary["available"])
        self.assertIsNone(context_summary["stage"])
        self.assertIsNone(context_summary["risk_level"])
        self.assertEqual(context_summary["matched_rule_count"], 0)
        self.assertEqual(context_summary["evidence_result_count"], 0)
        self.assertEqual(context_summary["evidence_bundle_count"], 0)
        self.assertEqual(context_summary["candidate_action_count"], 0)
        self.assertEqual(context_summary["blocked_action_count"], 0)
        self.assertFalse(context_summary["dynamic_state_present"])

    def test_build_online_data_browser_link_preserves_zero_citation_coverage(self):
        context = dict(FAKE_CONTEXT)
        context["citation_audit"] = {"citation_coverage": 0.0}
        context["run_summary"] = {**FAKE_CONTEXT["run_summary"], "citation_coverage": 1.0}

        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=FAKE_CONTEXT["scenario_input"],
                latest_context=context,
                latest_record=None,
            )

        self.assertEqual(link["latest_context_summary"]["citation_coverage"], 0.0)

    def test_build_online_data_browser_link_with_latest_record(self):
        record = {
            "incident_id": "admin-incident-test",
            "status": "pending_approval",
            "risk_level": "high",
            "hitl_status": "awaiting_human_confirmation",
            "final_status": "awaiting_human_confirmation",
            "final_response_allowed": False,
            "evidence_bundle_count": 1,
            "approval_boundary": "demo-only boundary",
            "real_world_execution_allowed": False,
            "context_snapshot": {"full": "not exposed"},
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=FAKE_CONTEXT["scenario_input"],
                latest_context=dict(FAKE_CONTEXT),
                latest_record=record,
            )

        record_summary = link["latest_record_summary"]
        self.assertEqual(link["link_status"], "incident_record_available")
        self.assertTrue(record_summary["available"])
        self.assertEqual(record_summary["incident_id"], "admin-incident-test")
        self.assertEqual(record_summary["status"], "pending_approval")
        self.assertTrue(record_summary["approval_boundary_present"])
        self.assertFalse(record_summary["real_world_execution_allowed"])
        self.assertNotIn("context_snapshot", json.dumps(record_summary, ensure_ascii=False))

    def test_build_online_data_browser_link_counts_runtime_jsonl_without_dumping_contents(self):
        secret = "DO_NOT_DUMP_RUNTIME_LOG_CONTENT"
        with tempfile.TemporaryDirectory() as tmpdir:
            runtime_dir = Path(tmpdir)
            (runtime_dir / "admin_audit_log.jsonl").write_text(
                json.dumps({"secret": secret}) + "\n\n" + json.dumps({"row": 2}) + "\n",
                encoding="utf-8",
            )
            (runtime_dir / "admin_incidents.jsonl").write_text(
                json.dumps({"incident": secret}) + "\n",
                encoding="utf-8",
            )

            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=runtime_dir,
                session=self.fake_session_summary(),
                latest_scenario=None,
                latest_context=None,
                latest_record=None,
            )

        runtime_summary = link["runtime_reference_summary"]
        self.assertTrue(runtime_summary["audit_log_exists"])
        self.assertTrue(runtime_summary["incident_log_exists"])
        self.assertEqual(runtime_summary["audit_log_record_count"], 2)
        self.assertEqual(runtime_summary["incident_log_record_count"], 1)
        self.assertNotIn(secret, json.dumps(link, ensure_ascii=False))

    def test_build_online_data_browser_link_does_not_dump_full_scenario_or_context(self):
        full_scenario = "购物中心三楼电气间起火。" * 50 + "FULL_SCENARIO_SECRET"
        context = dict(FAKE_CONTEXT)
        context["evidence_results"] = [{"chunk_text": "EVIDENCE_SECRET"}]
        context["matched_rules"] = [{"rule_body": "RULE_BODY_SECRET"}]
        context["final_display"] = {"display_text": "FINAL_RESPONSE_SECRET"}

        with tempfile.TemporaryDirectory() as tmpdir:
            link = self.cross_module_link_adapter.build_online_data_browser_link(
                repo_root=REPO_ROOT,
                runtime_dir=Path(tmpdir),
                session=self.fake_session_summary(),
                latest_scenario=full_scenario,
                latest_context=context,
                latest_record=None,
            )

        payload = json.dumps(link, ensure_ascii=False)
        self.assertNotIn(full_scenario, payload)
        self.assertNotIn("FULL_SCENARIO_SECRET", payload)
        self.assertNotIn("EVIDENCE_SECRET", payload)
        self.assertNotIn("RULE_BODY_SECRET", payload)
        self.assertNotIn("FINAL_RESPONSE_SECRET", payload)

    def test_build_online_evaluation_link_no_context(self):
        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=None,
            latest_context=None,
            latest_record=None,
        )

        self.assertEqual(link["stage"], "admin_online_evaluation_link_v1")
        self.assertEqual(link["link_status"], "no_online_context")
        self.assertEqual(link["metric_binding_status"], "not_available")
        self.assertTrue(link["read_only"])
        self.assertTrue(link["preview_only"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["allow_llm"])
        self.assertFalse(link["allow_persist"])
        self.assertFalse(link["processed_assets_modified"])
        self.assertFalse(link["writes_runtime"])
        self.assertFalse(link["runtime_records_written"])
        self.assertFalse(link["writes_processed_assets"])
        self.assertFalse(link["evaluation_executed"])
        self.assertFalse(link["scenario_matrix_executed"])
        self.assertFalse(link["ablation_executed"])
        self.assertFalse(link["experiment_database_written"])
        self.assertFalse(link["evaluation_readiness"]["ready_for_preview_metric_binding"])

    def test_build_online_evaluation_link_with_scenario_only(self):
        scenario = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=scenario,
            latest_context=None,
            latest_record=None,
        )

        self.assertEqual(link["link_status"], "scenario_input_available")
        self.assertEqual(link["metric_binding_status"], "scenario_only")
        self.assertTrue(link["scenario_summary"]["available"])
        self.assertTrue(link["scenario_summary"]["truncated"])
        self.assertFalse(link["online_metric_preview"]["available"])
        self.assertEqual(
            link["evaluation_readiness"]["reason"],
            "scenario_available_but_integrated_context_not_available",
        )
        self.assertNotIn(scenario, json.dumps(link, ensure_ascii=False))

    def test_build_online_evaluation_link_with_empty_context_keeps_binding_consistent(self):
        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario="shopping mall fire",
            latest_context={},
            latest_record=None,
        )

        self.assertEqual(link["link_status"], "context_available")
        self.assertEqual(link["metric_binding_status"], "preview_metrics_available")
        self.assertTrue(link["online_metric_preview"]["available"])
        self.assertTrue(link["online_metric_preview"]["computed_from_latest_context"])
        self.assertTrue(link["evaluation_readiness"]["ready_for_preview_metric_binding"])
        self.assertEqual(set(link["missing_metric_inputs"]), set(self.cross_module_link_adapter.PREVIEW_METRIC_IDS))

    def test_build_online_evaluation_link_with_latest_context_metrics(self):
        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=FAKE_CONTEXT["scenario_input"],
            latest_context=dict(FAKE_CONTEXT),
            latest_record=None,
        )

        metric_by_id = {
            metric["metric_id"]: metric
            for metric in link["online_metric_preview"]["metrics"]
        }
        self.assertEqual(link["link_status"], "context_available")
        self.assertEqual(link["metric_binding_status"], "preview_metrics_available")
        self.assertTrue(link["online_metric_preview"]["available"])
        self.assertTrue(link["online_metric_preview"]["computed_from_latest_context"])
        self.assertTrue(link["online_metric_preview"]["computed_in_phase_5_2"])
        self.assertTrue(link["evaluation_readiness"]["ready_for_preview_metric_binding"])
        self.assertEqual(metric_by_id["citation_coverage"]["value"], 1.0)
        self.assertEqual(metric_by_id["evidence_bundle_count"]["value"], 1)
        self.assertEqual(metric_by_id["matched_rule_count"]["value"], 1)
        self.assertEqual(metric_by_id["evidence_result_count"]["value"], 1)
        self.assertEqual(metric_by_id["candidate_action_count"]["value"], 1)
        self.assertEqual(metric_by_id["blocked_action_count"]["value"], 0)
        self.assertEqual(metric_by_id["hitl_status"]["value"], "awaiting_human_confirmation")
        self.assertFalse(metric_by_id["final_response_allowed"]["value"])
        self.assertTrue(metric_by_id["dynamic_state_presence"]["value"])
        self.assertTrue(metric_by_id["risk_level_present"]["value"])
        self.assertTrue(metric_by_id["decision_gate_present"]["value"])

    def test_build_online_evaluation_link_with_latest_record(self):
        record = {
            "incident_id": "admin-incident-test",
            "status": "pending_approval",
            "risk_level": "high",
            "hitl_status": "awaiting_human_confirmation",
            "final_status": "awaiting_human_confirmation",
            "final_response_allowed": False,
            "evidence_bundle_count": 1,
            "approval_boundary": "demo-only boundary",
        }
        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=FAKE_CONTEXT["scenario_input"],
            latest_context=dict(FAKE_CONTEXT),
            latest_record=record,
        )

        self.assertEqual(link["link_status"], "incident_record_available")
        self.assertEqual(link["metric_binding_status"], "preview_metrics_available")
        self.assertTrue(link["latest_record_summary"]["available"])
        self.assertEqual(link["latest_record_summary"]["incident_id"], "admin-incident-test")
        self.assertTrue(link["latest_record_summary"]["approval_boundary_present"])

    def test_build_online_evaluation_link_lists_missing_metric_inputs(self):
        context = {
            "stage": "integrated_prototype_walkthrough_v1",
            "run_summary": {"status": "completed"},
            "agent_output": {},
        }
        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario="shopping mall fire",
            latest_context=context,
            latest_record=None,
        )

        missing = set(link["missing_metric_inputs"])
        self.assertIn("citation_coverage", missing)
        self.assertIn("evidence_bundle_count", missing)
        self.assertIn("safety_status", missing)
        self.assertIn("hitl_status", missing)
        self.assertIn("final_response_allowed", missing)
        self.assertEqual(link["metric_binding_status"], "preview_metrics_available")

    def test_build_online_evaluation_link_does_not_dump_full_context_or_evidence(self):
        scenario = "购物中心三楼电气间起火。" * 50 + "FULL_SCENARIO_SECRET"
        context = dict(FAKE_CONTEXT)
        context["full_context_note"] = "FULL_CONTEXT_SECRET"
        context["evidence_results"] = [{"chunk_text": "EVIDENCE_SECRET"}]
        context["matched_rules"] = [{"rule_body": "RULE_BODY_SECRET"}]
        context["final_display"] = {"display_text": "FINAL_RESPONSE_SECRET"}

        link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=scenario,
            latest_context=context,
            latest_record=None,
        )

        payload = json.dumps(link, ensure_ascii=False)
        self.assertNotIn(scenario, payload)
        self.assertNotIn("FULL_SCENARIO_SECRET", payload)
        self.assertNotIn("FULL_CONTEXT_SECRET", payload)
        self.assertNotIn("EVIDENCE_SECRET", payload)
        self.assertNotIn("RULE_BODY_SECRET", payload)
        self.assertNotIn("FINAL_RESPONSE_SECRET", payload)

    def test_build_offline_data_browser_link_missing_summary(self):
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary={},
        )

        self.assertEqual(link["stage"], "admin_offline_data_browser_link_v1")
        self.assertEqual(link["link_status"], "dry_run_summary_missing")
        self.assertTrue(link["read_only"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["allow_llm"])
        self.assertFalse(link["allow_persist"])
        self.assertFalse(link["automatic_ingestion_performed"])
        self.assertFalse(link["processed_assets_modified"])
        self.assertFalse(link["raw_assets_modified"])
        self.assertFalse(link["interim_assets_modified"])
        self.assertFalse(link["writes_runtime"])
        self.assertFalse(link["runtime_records_written"])
        self.assertFalse(link["writes_processed_assets"])
        self.assertFalse(link["offline_refresh_executed"])
        self.assertFalse(link["crawler_started"])
        self.assertFalse(link["scheduler_started"])
        self.assertFalse(link["external_network_called"])

    def test_build_offline_data_browser_link_none_summary(self):
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=None,
        )

        self.assertEqual(link["link_status"], "dry_run_summary_missing")
        self.assertFalse(link["source_category_summary"]["available"])
        self.assertFalse(link["asset_readiness_link_summary"]["available"])
        self.assertFalse(link["pipeline_stage_link_summary"]["available"])
        self.assertFalse(link["review_gate_summary"]["available"])
        self.assertIn("offline_dry_run_summary_missing", link["warnings"])

    def test_build_offline_data_browser_link_invalid_summary(self):
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary={
                "stage": "unexpected_stage",
                "source_registry_preview": {
                    "source_categories": [
                        {
                            "category_id": "malformed_category_should_not_parse",
                            "automatic_ingestion_allowed": True,
                            "human_review_required": False,
                        }
                    ],
                },
                "asset_readiness_summary": {
                    "outside": {
                        "path": "MALFORMED_PATH_SHOULD_NOT_PARSE",
                        "exists": True,
                    }
                },
                "pipeline_stage_preview": {
                    "pipeline_executed": True,
                    "stages": [
                        {
                            "stage_id": "malformed_stage_should_not_parse",
                            "execution_allowed_in_phase_4": True,
                            "writes_assets": True,
                            "human_review_required": False,
                        }
                    ],
                },
                "review_gates": [
                    {
                        "gate_id": "malformed_gate_should_not_parse",
                        "status": "approved",
                        "automatic_approval_allowed": True,
                    }
                ],
            },
        )

        self.assertEqual(link["link_status"], "dry_run_summary_invalid")
        self.assertIn("offline_dry_run_summary_invalid", link["warnings"])
        self.assertFalse(link["source_category_summary"]["available"])
        self.assertFalse(link["asset_readiness_link_summary"]["available"])
        self.assertFalse(link["pipeline_stage_link_summary"]["available"])
        self.assertFalse(link["review_gate_summary"]["available"])
        payload = json.dumps(link, ensure_ascii=False)
        self.assertNotIn("malformed_category_should_not_parse", payload)
        self.assertNotIn("MALFORMED_PATH_SHOULD_NOT_PARSE", payload)
        self.assertNotIn("malformed_stage_should_not_parse", payload)
        self.assertNotIn("malformed_gate_should_not_parse", payload)

    def test_build_offline_data_browser_link_with_dry_run_summary(self):
        summary = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=summary,
        )

        self.assertEqual(link["stage"], "admin_offline_data_browser_link_v1")
        self.assertEqual(link["link_type"], "offline_knowledge_flow_to_data_browser")
        self.assertEqual(link["link_status"], "dry_run_summary_available")
        self.assertTrue(link["source_category_summary"]["available"])
        self.assertFalse(link["pipeline_stage_link_summary"]["pipeline_executed"])
        self.assertFalse(link["review_gate_summary"]["automatic_approval_allowed"])
        self.assertFalse(link["processed_assets_modified"])
        self.assertFalse(link["offline_refresh_executed"])
        self.assertFalse(link["crawler_started"])
        self.assertFalse(link["scheduler_started"])

    def test_build_offline_data_browser_link_source_category_summary(self):
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=self.fake_offline_dry_run_summary(),
        )

        source_summary = link["source_category_summary"]
        self.assertTrue(source_summary["available"])
        self.assertEqual(source_summary["category_count"], 3)
        self.assertEqual(source_summary["category_ids"], ["regulations", "accident_cases", "sop_guidance"])
        self.assertFalse(source_summary["automatic_ingestion_allowed"])
        self.assertTrue(source_summary["all_require_human_review"])

    def test_build_offline_data_browser_link_asset_readiness_summary_is_bounded(self):
        summary = self.fake_offline_dry_run_summary()
        summary["asset_readiness_summary"] = {
            f"data/raw/source_{index}": {
                "path": f"data/raw/source_{index}",
                "exists": index % 2 == 0,
                "sample_files": [f"file_{index}_SHOULD_NOT_APPEAR"],
            }
            for index in range(25)
        }

        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=summary,
        )

        asset_summary = link["asset_readiness_link_summary"]
        self.assertEqual(asset_summary["asset_path_count"], 25)
        self.assertLessEqual(len(asset_summary["sample_existing_paths"]), 10)
        self.assertLessEqual(len(asset_summary["sample_missing_paths"]), 10)
        self.assertFalse(asset_summary["raw_assets_modified"])
        self.assertFalse(asset_summary["interim_assets_modified"])
        self.assertFalse(asset_summary["processed_assets_modified"])
        self.assertNotIn("SHOULD_NOT_APPEAR", json.dumps(link, ensure_ascii=False))

    def test_build_offline_data_browser_link_pipeline_stage_summary(self):
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=self.fake_offline_dry_run_summary(),
        )

        pipeline_summary = link["pipeline_stage_link_summary"]
        self.assertTrue(pipeline_summary["available"])
        self.assertFalse(pipeline_summary["pipeline_executed"])
        self.assertEqual(pipeline_summary["stage_count"], 3)
        self.assertEqual(pipeline_summary["execution_allowed_in_phase_4_count"], 0)
        self.assertEqual(pipeline_summary["write_stage_count"], 2)
        self.assertEqual(pipeline_summary["human_review_required_count"], 3)
        self.assertEqual(pipeline_summary["write_stage_ids"], ["rule_asset_update", "kg_evidence_update"])

    def test_build_offline_data_browser_link_review_gate_summary(self):
        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=self.fake_offline_dry_run_summary(),
        )

        gate_summary = link["review_gate_summary"]
        self.assertTrue(gate_summary["available"])
        self.assertEqual(gate_summary["gate_count"], 2)
        self.assertEqual(
            gate_summary["gate_ids"],
            ["source_review_required", "processed_asset_write_review_required"],
        )
        self.assertFalse(gate_summary["automatic_approval_allowed"])
        self.assertTrue(gate_summary["all_gates_not_requested"])

    def test_build_offline_data_browser_link_does_not_dump_file_lists_or_contents(self):
        summary = self.fake_offline_dry_run_summary()
        summary["deferred_scope"] = [f"item_{index}" for index in range(25)]

        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=summary,
        )

        payload = json.dumps(link, ensure_ascii=False)
        self.assertNotIn("FULL_FILE_LIST_SECRET", payload)
        self.assertNotIn("RAW_FILE_CONTENT_SECRET", payload)
        self.assertNotIn("SCHEMA_PREVIEW_SECRET", payload)
        self.assertEqual(len(link["deferred_scope"]), 20)
        self.assertIn("deferred_scope_truncated", link["warnings"])

    def test_build_offline_data_browser_link_bounds_source_warnings(self):
        summary = self.fake_offline_dry_run_summary()
        long_warning = "W" * 250
        summary["warnings"] = [long_warning for _ in range(25)]

        link = self.cross_module_link_adapter.build_offline_data_browser_link(
            offline_dry_run_summary=summary,
        )

        source_warnings = [warning for warning in link["warnings"] if warning.startswith("W")]
        self.assertEqual(len(source_warnings), 20)
        self.assertTrue(
            all(len(warning) <= self.cross_module_link_adapter.MAX_LINK_WARNING_CHARS for warning in source_warnings)
        )
        self.assertIn("source_warnings_truncated", link["warnings"])
        self.assertIn("source_warning_text_truncated", link["warnings"])
        self.assertNotIn(long_warning, json.dumps(link, ensure_ascii=False))

    def test_build_offline_evaluation_link_missing_summary(self):
        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=None,
        )

        self.assertEqual(link["stage"], "admin_offline_evaluation_link_v1")
        self.assertEqual(link["link_status"], "dry_run_summary_missing")
        self.assertEqual(link["evaluation_binding_status"], "not_available")
        self.assertTrue(link["read_only"])
        self.assertTrue(link["preview_only"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["allow_llm"])
        self.assertFalse(link["allow_persist"])
        self.assertFalse(link["automatic_ingestion_performed"])
        self.assertFalse(link["processed_assets_modified"])
        self.assertFalse(link["raw_assets_modified"])
        self.assertFalse(link["interim_assets_modified"])
        self.assertFalse(link["writes_runtime"])
        self.assertFalse(link["runtime_records_written"])
        self.assertFalse(link["writes_processed_assets"])
        self.assertFalse(link["offline_refresh_executed"])
        self.assertFalse(link["crawler_started"])
        self.assertFalse(link["scheduler_started"])
        self.assertFalse(link["evaluation_executed"])
        self.assertFalse(link["scenario_matrix_executed"])
        self.assertFalse(link["ablation_executed"])
        self.assertFalse(link["experiment_database_written"])
        self.assertFalse(link["evaluation_readiness"]["ready_for_preview_metric_binding"])

    def test_build_offline_evaluation_link_invalid_summary(self):
        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary={
                "stage": "unexpected_stage",
                "source_registry_preview": {
                    "source_categories": [{"category_id": "SOURCE_REGISTRY_SECRET"}],
                },
                "asset_readiness_summary": {
                    "secret": {"path": "FULL_FILE_LIST_SECRET", "exists": True},
                },
            },
        )

        self.assertEqual(link["link_status"], "dry_run_summary_invalid")
        self.assertEqual(link["evaluation_binding_status"], "not_available")
        self.assertFalse(link["offline_evaluation_input_summary"]["available"])
        self.assertFalse(link["knowledge_asset_metric_preview"]["available"])
        self.assertIn("offline_dry_run_summary_invalid", link["warnings"])
        payload = json.dumps(link, ensure_ascii=False)
        self.assertNotIn("SOURCE_REGISTRY_SECRET", payload)
        self.assertNotIn("FULL_FILE_LIST_SECRET", payload)

    def test_build_offline_evaluation_link_with_dry_run_summary(self):
        summary = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)
        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=summary,
        )

        self.assertEqual(link["stage"], "admin_offline_evaluation_link_v1")
        self.assertEqual(link["link_type"], "offline_knowledge_flow_to_evaluation_preview")
        self.assertEqual(link["link_status"], "dry_run_summary_available")
        self.assertIn(link["evaluation_binding_status"], {"preview_inputs_available", "preview_inputs_partial"})
        self.assertTrue(link["knowledge_asset_metric_preview"]["available"])
        self.assertTrue(link["evaluation_readiness"]["ready_for_preview_metric_binding"])
        self.assertFalse(link["evaluation_executed"])
        self.assertFalse(link["scenario_matrix_executed"])
        self.assertFalse(link["ablation_executed"])
        self.assertFalse(link["experiment_database_written"])
        self.assertFalse(link["report_directory_database_created"])

    def test_build_offline_evaluation_link_input_summary(self):
        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=self.fake_offline_dry_run_summary(),
        )

        summary = link["offline_evaluation_input_summary"]
        self.assertTrue(summary["available"])
        self.assertTrue(summary["source_categories_available"])
        self.assertTrue(summary["asset_readiness_available"])
        self.assertTrue(summary["pipeline_stage_preview_available"])
        self.assertTrue(summary["review_gates_available"])
        self.assertTrue(summary["deferred_scope_available"])
        self.assertEqual(summary["source_category_count"], 3)
        self.assertEqual(summary["asset_path_count"], 3)
        self.assertEqual(summary["pipeline_stage_count"], 3)
        self.assertEqual(summary["review_gate_count"], 2)
        self.assertEqual(link["evaluation_binding_status"], "preview_inputs_available")

    def test_build_offline_evaluation_link_metric_preview(self):
        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=self.fake_offline_dry_run_summary(),
        )

        metrics = {
            metric["metric_id"]: metric
            for metric in link["knowledge_asset_metric_preview"]["metrics"]
        }
        self.assertTrue(link["knowledge_asset_metric_preview"]["computed_from_offline_dry_run"])
        self.assertTrue(link["knowledge_asset_metric_preview"]["computed_in_phase_5_4"])
        self.assertEqual(metrics["source_category_count"]["value"], 3)
        self.assertTrue(metrics["source_categories_require_human_review"]["value"])
        self.assertFalse(metrics["automatic_ingestion_allowed"]["value"])
        self.assertEqual(metrics["asset_path_count"]["value"], 3)
        self.assertEqual(metrics["existing_asset_path_count"]["value"], 2)
        self.assertEqual(metrics["missing_asset_path_count"]["value"], 1)
        self.assertEqual(metrics["processed_asset_path_count"]["value"], 1)
        self.assertEqual(metrics["pipeline_stage_count"]["value"], 3)
        self.assertEqual(metrics["pipeline_execution_allowed_count"]["value"], 0)
        self.assertEqual(metrics["future_write_stage_count"]["value"], 2)
        self.assertEqual(metrics["human_review_required_stage_count"]["value"], 3)
        self.assertEqual(metrics["review_gate_count"]["value"], 2)
        self.assertFalse(metrics["automatic_review_approval_allowed"]["value"])
        self.assertTrue(metrics["all_review_gates_not_requested"]["value"])
        self.assertEqual(metrics["deferred_scope_count"]["value"], 2)

    def test_build_offline_evaluation_link_partial_inputs(self):
        summary = self.fake_offline_dry_run_summary()
        summary.pop("review_gates")
        summary.pop("deferred_scope")

        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=summary,
        )

        self.assertEqual(link["link_status"], "dry_run_summary_available")
        self.assertEqual(link["evaluation_binding_status"], "preview_inputs_partial")
        self.assertEqual(
            set(link["missing_evaluation_inputs"]),
            {"review_gates", "deferred_scope"},
        )
        self.assertTrue(link["evaluation_readiness"]["ready_for_preview_metric_binding"])
        self.assertEqual(
            link["evaluation_readiness"]["reason"],
            "offline_dry_run_available_but_some_preview_inputs_missing",
        )

    def test_build_offline_evaluation_link_deferred_scope_is_bounded(self):
        summary = self.fake_offline_dry_run_summary()
        summary["deferred_scope"] = [f"offline_item_{index}" for index in range(25)]

        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=summary,
        )

        self.assertLessEqual(len(link["deferred_scope"]), 20)
        self.assertIn("deferred_scope_truncated", link["warnings"])
        self.assertIn("full_benchmark_execution", link["deferred_scope"])

    def test_build_offline_evaluation_link_does_not_dump_file_lists_or_contents(self):
        summary = self.fake_offline_dry_run_summary()
        summary["source_registry_preview"]["source_categories"][0]["display_name"] = "SOURCE_REGISTRY_SECRET"
        summary["warnings"] = [("W" * 250) + "RAW_FILE_CONTENT_SECRET" for _ in range(25)]

        link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=summary,
        )

        payload = json.dumps(link, ensure_ascii=False)
        self.assertNotIn("FULL_FILE_LIST_SECRET", payload)
        self.assertNotIn("RAW_FILE_CONTENT_SECRET", payload)
        self.assertNotIn("SCHEMA_PREVIEW_SECRET", payload)
        self.assertNotIn("SOURCE_REGISTRY_SECRET", payload)
        self.assertEqual(link["warning_count"], 25)
        self.assertEqual(link["source_warning_count"], 25)
        self.assertIn("source_warnings_truncated", link["warnings"])
        self.assertIn("source_warning_text_truncated", link["warnings"])

    def test_build_versioned_evaluation_summary_returns_expected_structure(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        self.assertEqual(summary["stage"], "admin_versioned_evaluation_summary_v1")
        self.assertEqual(summary["summary_version"], "v1")
        self.assertEqual(summary["schema_version"], "admin_versioned_evaluation_summary_schema_v1")
        self.assertEqual(summary["summary_type"], "preview_only_evaluation_summary")
        self.assertIn("source_link_summary", summary)
        self.assertIn("online_preview_summary", summary)
        self.assertIn("offline_preview_summary", summary)
        self.assertIn("metric_group_summary", summary)
        self.assertIn("readiness_summary", summary)
        self.assertIn("safety_boundary_summary", summary)
        self.assertIn("missing_inputs_summary", summary)

    def test_build_versioned_evaluation_summary_is_preview_only(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        self.assertTrue(summary["read_only"])
        self.assertTrue(summary["preview_only"])
        self.assertFalse(summary["real_world_execution_allowed"])
        self.assertFalse(summary["allow_llm"])
        self.assertFalse(summary["allow_persist"])
        self.assertFalse(summary["evaluation_executed"])
        self.assertFalse(summary["scenario_matrix_executed"])
        self.assertFalse(summary["ablation_executed"])
        self.assertFalse(summary["experiment_database_written"])
        self.assertFalse(summary["report_directory_database_created"])
        self.assertFalse(summary["processed_assets_modified"])
        self.assertFalse(summary["writes_runtime"])
        self.assertFalse(summary["runtime_records_written"])
        self.assertFalse(summary["writes_processed_assets"])
        self.assertFalse(summary["safety_boundary_summary"]["benchmark_execution_allowed"])

    def test_build_versioned_evaluation_summary_uses_online_and_offline_links(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        source_summary = summary["source_link_summary"]
        self.assertEqual(source_summary["evaluation_preview_stage"], "admin_evaluation_preview_adapter_v1")
        self.assertEqual(source_summary["online_link_stage"], "admin_online_evaluation_link_v1")
        self.assertEqual(source_summary["offline_link_stage"], "admin_offline_evaluation_link_v1")
        self.assertTrue(source_summary["online_link_available"])
        self.assertTrue(source_summary["offline_link_available"])
        self.assertEqual(
            source_summary["cross_module_links_required"],
            ["online_incident_flow", "offline_knowledge_flow"],
        )

    def test_build_versioned_evaluation_summary_metric_group_summary(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        metric_group = summary["metric_group_summary"]
        online_group = metric_group["online_incident_metrics"]
        offline_group = metric_group["offline_knowledge_metrics"]
        self.assertTrue(online_group["group_available"])
        self.assertTrue(offline_group["group_available"])
        self.assertEqual(online_group["metric_count"], 12)
        self.assertEqual(offline_group["metric_count"], 15)
        self.assertEqual(
            metric_group["combined_preview_metric_count"],
            online_group["metric_count"] + offline_group["metric_count"],
        )
        self.assertFalse(metric_group["benchmark_metrics_executed"])
        self.assertEqual(metric_group["benchmark_metric_count"], 0)

    def test_build_versioned_evaluation_summary_readiness_both_available(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        readiness = summary["readiness_summary"]
        self.assertTrue(readiness["ready_for_preview_report"])
        self.assertFalse(readiness["ready_for_full_benchmark"])
        self.assertFalse(readiness["ready_for_ablation"])
        self.assertFalse(readiness["ready_for_scenario_matrix"])
        self.assertTrue(readiness["online_preview_ready"])
        self.assertTrue(readiness["offline_preview_ready"])
        self.assertEqual(readiness["reason"], "online_and_offline_preview_metrics_available")

    def test_build_versioned_evaluation_summary_readiness_online_only(self):
        evaluation_preview, online_link, _offline_link = self.fake_versioned_evaluation_inputs()
        offline_link = self.cross_module_link_adapter.build_offline_evaluation_link(offline_dry_run_summary=None)

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        readiness = summary["readiness_summary"]
        self.assertTrue(readiness["ready_for_preview_report"])
        self.assertTrue(readiness["online_preview_ready"])
        self.assertFalse(readiness["offline_preview_ready"])
        self.assertEqual(readiness["reason"], "online_preview_only")

    def test_build_versioned_evaluation_summary_readiness_offline_only(self):
        evaluation_preview, _online_link, offline_link = self.fake_versioned_evaluation_inputs()
        online_link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=None,
            latest_context=None,
            latest_record=None,
        )

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        readiness = summary["readiness_summary"]
        self.assertTrue(readiness["ready_for_preview_report"])
        self.assertFalse(readiness["online_preview_ready"])
        self.assertTrue(readiness["offline_preview_ready"])
        self.assertEqual(readiness["reason"], "offline_preview_only")

    def test_build_versioned_evaluation_summary_missing_inputs_summary(self):
        evaluation_preview, _online_link, _offline_link = self.fake_versioned_evaluation_inputs()
        online_link = self.cross_module_link_adapter.build_online_evaluation_link(
            latest_scenario=None,
            latest_context=None,
            latest_record=None,
        )
        partial_summary = self.fake_offline_dry_run_summary()
        partial_summary.pop("review_gates")
        partial_summary.pop("deferred_scope")
        offline_link = self.cross_module_link_adapter.build_offline_evaluation_link(
            offline_dry_run_summary=partial_summary,
        )

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        missing = summary["missing_inputs_summary"]
        self.assertGreater(missing["online_missing_metric_count"], 0)
        self.assertGreater(missing["offline_missing_metric_count"], 0)
        self.assertEqual(
            set(missing["offline_missing_evaluation_inputs"]),
            {"review_gates", "deferred_scope"},
        )
        self.assertEqual(missing["offline_missing_evaluation_input_count"], 2)

    def test_build_versioned_evaluation_summary_deferred_scope_is_bounded(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()
        evaluation_preview["deferred_scope"] = [f"eval_deferred_{index}" for index in range(20)]
        online_link["deferred_scope"] = [f"online_deferred_{index}" for index in range(20)]
        offline_link["deferred_scope"] = [f"offline_deferred_{index}" for index in range(20)] + [
            "data/raw/RAW_PATH_SECRET"
        ]

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        self.assertLessEqual(len(summary["deferred_scope"]), 30)
        self.assertIn("deferred_scope_truncated", summary["warnings"])
        self.assertIn("deferred_scope_item_skipped", summary["warnings"])
        self.assertIn("full_benchmark_execution", summary["deferred_scope"])
        self.assertNotIn("RAW_PATH_SECRET", json.dumps(summary, ensure_ascii=False))

    def test_build_versioned_evaluation_summary_does_not_dump_raw_links_or_secrets(self):
        evaluation_preview, online_link, offline_link = self.fake_versioned_evaluation_inputs()
        evaluation_preview["raw_preview_secret"] = "FULL_CONTEXT_SECRET"
        online_link["scenario_summary"] = {"scenario_preview": "FULL_SCENARIO_SECRET"}
        online_link["online_metric_preview"]["metrics"][0]["value"] = "EVIDENCE_SECRET"
        online_link["latest_record_summary"] = {"rule_body": "RULE_BODY_SECRET"}
        online_link["final_response_text"] = "FINAL_RESPONSE_SECRET"
        offline_link["knowledge_asset_metric_preview"]["metrics"][0]["value"] = "FULL_FILE_LIST_SECRET"
        offline_link["raw_content"] = "RAW_FILE_CONTENT_SECRET"
        offline_link["schema_preview"] = "SCHEMA_PREVIEW_SECRET"
        offline_link["source_registry"] = "SOURCE_REGISTRY_SECRET"
        offline_link["warnings"] = ["RAW_WARNING_SECRET"]

        summary = self.versioned_summary_adapter.build_versioned_evaluation_summary(
            evaluation_preview=evaluation_preview,
            online_evaluation_link=online_link,
            offline_evaluation_link=offline_link,
        )

        payload = json.dumps(summary, ensure_ascii=False)
        for secret in {
            "FULL_SCENARIO_SECRET",
            "FULL_CONTEXT_SECRET",
            "EVIDENCE_SECRET",
            "RULE_BODY_SECRET",
            "FINAL_RESPONSE_SECRET",
            "FULL_FILE_LIST_SECRET",
            "RAW_FILE_CONTENT_SECRET",
            "SCHEMA_PREVIEW_SECRET",
            "SOURCE_REGISTRY_SECRET",
            "RAW_WARNING_SECRET",
        }:
            self.assertNotIn(secret, payload)

    def test_build_full_system_walkthrough_summary_returns_expected_structure(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)

        self.assertEqual(summary["stage"], "admin_full_system_walkthrough_summary_v1")
        self.assertEqual(summary["walkthrough_version"], "v1")
        self.assertEqual(summary["summary_type"], "admin_full_system_walkthrough")
        self.assertTrue(summary["research_demo_only"])
        self.assertFalse(summary["real_world_execution_allowed"])
        for key in {
            "scenario_summary",
            "component_status_summary",
            "online_flow_summary",
            "hitl_summary",
            "data_browser_summary",
            "offline_knowledge_summary",
            "evaluation_summary",
            "versioned_evaluation_summary",
            "cross_module_link_summary",
            "safety_boundary_summary",
            "readiness_summary",
            "deferred_scope",
            "warnings",
        }:
            self.assertIn(key, summary)

    def test_build_full_system_walkthrough_summary_component_statuses(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)
        components = summary["component_status_summary"]

        self.assertEqual(components["online_incident_flow"]["status"], "completed")
        self.assertEqual(components["online_incident_flow"]["mode"], "run")
        self.assertEqual(components["data_browser"]["stage"], "admin_data_browser_readonly_v1")
        self.assertEqual(components["offline_knowledge_flow"]["mode"], "dry_run")
        self.assertEqual(components["evaluation_ablation"]["mode"], "preview")

    def test_build_full_system_walkthrough_summary_online_flow_is_bounded(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)
        online = summary["online_flow_summary"]

        self.assertEqual(online["risk_level"], "high")
        self.assertEqual(online["decision_gate"], "requires_human_confirmation")
        self.assertEqual(online["hitl_status"], "awaiting_human_confirmation")
        self.assertFalse(online["final_response_allowed"])
        self.assertEqual(online["matched_rule_count"], 1)
        self.assertEqual(online["evidence_result_count"], 1)
        self.assertEqual(online["candidate_action_count"], 1)
        self.assertEqual(online["blocked_action_count"], 0)
        self.assertTrue(online["dynamic_state_present"])
        payload = json.dumps(online, ensure_ascii=False)
        self.assertNotIn("structured_incident", payload)
        self.assertNotIn("Demo-only response", payload)

    def test_build_full_system_walkthrough_summary_hitl_boundary(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)
        hitl = summary["hitl_summary"]

        self.assertEqual(hitl["admin_workflow_status"], "pending_approval")
        self.assertTrue(hitl["approval_boundary_present"])
        self.assertEqual(hitl["underlying_hitl_status"], "awaiting_human_confirmation")
        self.assertFalse(hitl["real_world_execution_authorized"])

    def test_build_full_system_walkthrough_summary_bounded_component_references(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)

        data = summary["data_browser_summary"]
        self.assertEqual(data["asset_group_count"], 7)
        self.assertEqual(data["online_link_status"], "context_available")
        self.assertEqual(data["offline_link_status"], "dry_run_summary_available")
        self.assertTrue(data["read_only"])
        offline = summary["offline_knowledge_summary"]
        self.assertTrue(offline["dry_run_only"])
        self.assertEqual(offline["source_category_count"], 3)
        self.assertEqual(offline["asset_path_count"], 3)
        self.assertEqual(offline["pipeline_stage_count"], 3)
        self.assertEqual(offline["review_gate_count"], 2)

    def test_build_full_system_walkthrough_summary_evaluation_reference(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)
        evaluation = summary["evaluation_summary"]
        versioned = summary["versioned_evaluation_summary"]

        self.assertTrue(evaluation["preview_only"])
        self.assertFalse(evaluation["evaluation_executed"])
        self.assertFalse(evaluation["scenario_matrix_executed"])
        self.assertTrue(evaluation["versioned_summary_available"])
        self.assertGreater(evaluation["combined_preview_metric_count"], 0)
        self.assertTrue(versioned["available"])
        self.assertEqual(versioned["stage"], "admin_versioned_evaluation_summary_v1")
        self.assertEqual(versioned["summary_version"], "v1")
        self.assertFalse(versioned["ready_for_full_benchmark"])

    def test_build_full_system_walkthrough_summary_readiness_all_available(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)
        readiness = summary["readiness_summary"]

        self.assertTrue(readiness["ready_for_demo_presentation"])
        self.assertFalse(readiness["ready_for_full_benchmark"])
        self.assertFalse(readiness["ready_for_real_world_operation"])
        self.assertEqual(readiness["reason"], "all_preview_components_available_for_demo_walkthrough")

    def test_build_full_system_walkthrough_summary_readiness_partial(self):
        inputs = self.fake_full_system_inputs()
        inputs["evaluation_result"] = None

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)
        readiness = summary["readiness_summary"]

        self.assertFalse(readiness["ready_for_demo_presentation"])
        self.assertEqual(readiness["reason"], "partial_preview_components_available")
        self.assertIn("partial_preview_components_available", summary["warnings"])
        self.assertIn("component_summary_missing", summary["warnings"])

    def test_build_full_system_walkthrough_summary_is_safe_by_default(self):
        inputs = self.fake_full_system_inputs()

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)

        self.assertTrue(summary["safe_by_default"])
        self.assertFalse(summary["allow_llm"])
        self.assertFalse(summary["allow_persist"])
        self.assertFalse(summary["automatic_ingestion_performed"])
        self.assertFalse(summary["processed_assets_modified"])
        self.assertFalse(summary["raw_assets_modified"])
        self.assertFalse(summary["interim_assets_modified"])
        self.assertFalse(summary["writes_processed_assets"])
        self.assertFalse(summary["evaluation_executed"])
        self.assertFalse(summary["scenario_matrix_executed"])
        self.assertFalse(summary["ablation_executed"])
        self.assertFalse(summary["offline_refresh_executed"])
        self.assertFalse(summary["crawler_started"])
        self.assertFalse(summary["scheduler_started"])
        self.assertIn("real_world_emergency_execution", summary["deferred_scope"])

    def test_build_full_system_walkthrough_summary_does_not_dump_raw_payloads_or_secrets(self):
        inputs = self.fake_full_system_inputs()
        inputs["scenario_text"] = "FULL_SCENARIO_SECRET " + str(inputs["scenario_text"])
        online = dict(inputs["online_result"])
        online["structured_incident"] = {"secret": "STRUCTURED_INCIDENT_SECRET"}
        online["matched_rules"] = [{"rule_body": "RULE_BODY_SECRET"}]
        online["evidence_results"] = [{"content": "EVIDENCE_SECRET"}]
        online["agent_output"] = {"candidate_actions": [{"text": "ACTION_TEXT_SECRET"}], "blocked_actions": []}
        online["final_display"] = {"display_text": "FINAL_RESPONSE_SECRET"}
        online["raw_context"] = "FULL_CONTEXT_SECRET"
        inputs["online_result"] = online
        offline_result = dict(inputs["offline_knowledge_result"])
        offline_summary = dict(offline_result["summary"])
        offline_summary["source_registry_preview"] = {"secret": "SOURCE_REGISTRY_SECRET"}
        offline_summary["warnings"] = ["RAW_WARNING_SECRET"]
        offline_result["summary"] = offline_summary
        inputs["offline_knowledge_result"] = offline_result

        summary = self.full_system_adapter.build_full_system_walkthrough_summary(**inputs)

        payload = json.dumps(summary, ensure_ascii=False)
        for secret in {
            "FULL_SCENARIO_SECRET",
            "FULL_CONTEXT_SECRET",
            "STRUCTURED_INCIDENT_SECRET",
            "EVIDENCE_SECRET",
            "RULE_BODY_SECRET",
            "ACTION_TEXT_SECRET",
            "FINAL_RESPONSE_SECRET",
            "FULL_FILE_LIST_SECRET",
            "RAW_FILE_CONTENT_SECRET",
            "SCHEMA_PREVIEW_SECRET",
            "SOURCE_REGISTRY_SECRET",
            "RAW_WARNING_SECRET",
        }:
            self.assertNotIn(secret, payload)

    def test_build_data_asset_summary_returns_expected_asset_groups(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        self.assertEqual(summary["stage"], "admin_data_browser_readonly_adapter_v1")
        self.assertTrue(summary["read_only"])
        self.assertEqual(
            set(summary["asset_groups"]),
            {
                "runtime",
                "raw",
                "interim",
                "processed",
                "processed_4a_cag_rules",
                "processed_4b_fire_kg_graphrag",
                "processed_4c_dynamic_tools",
            },
        )

    def test_build_data_asset_summary_handles_missing_directories(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        runtime = summary["asset_groups"]["runtime"]
        self.assertFalse(runtime["exists"])
        self.assertEqual(runtime["file_count"], 0)
        self.assertEqual(runtime["directory_count"], 0)
        self.assertIn("does not exist", runtime["warnings"][0])

    def test_summarize_asset_group_rejects_repo_prefix_sibling_escape(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            repo_root = temp_root / "repo"
            repo_root.mkdir()
            sibling_dir = temp_root / "repo_backup" / "data" / "raw"
            sibling_dir.mkdir(parents=True)
            (sibling_dir / "outside.txt").write_text("outside", encoding="utf-8")

            summary = self.adapter.summarize_asset_group(
                repo_root,
                "../repo_backup/data/raw",
                "raw",
            )

        self.assertFalse(summary["exists"])
        self.assertEqual(summary["file_count"], 0)
        self.assertEqual(summary["sample_files"], [])
        self.assertEqual(
            summary["warnings"],
            ["Asset path escapes repository root: ../repo_backup/data/raw"],
        )

    def test_build_data_asset_summary_ignores_cache_directories(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir) / "data" / "raw"
            raw_dir.mkdir(parents=True)
            (raw_dir / "keep.txt").write_text("keep", encoding="utf-8")

            cache_dir = raw_dir / ".pytest_cache"
            cache_dir.mkdir()
            (cache_dir / "ignored.txt").write_text("ignored", encoding="utf-8")

            pycache_dir = raw_dir / "__pycache__"
            pycache_dir.mkdir()
            (pycache_dir / "ignored.pyc").write_text("ignored", encoding="utf-8")

            nested_dir = raw_dir / "nested"
            nested_dir.mkdir()
            nested_cache_dir = nested_dir / ".ruff_cache"
            nested_cache_dir.mkdir()
            (nested_cache_dir / "ignored.txt").write_text("ignored", encoding="utf-8")

            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        raw = summary["asset_groups"]["raw"]
        self.assertEqual(raw["file_count"], 1)
        self.assertEqual(raw["directory_count"], 1)
        self.assertEqual(raw["sample_files"], ["data/raw/keep.txt"])
        self.assertNotIn("ignored", json.dumps(raw, ensure_ascii=False))

    def test_build_data_asset_summary_limits_sample_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            raw_dir = Path(tmpdir) / "data" / "raw"
            raw_dir.mkdir(parents=True)
            for index in range(12):
                (raw_dir / f"sample_{index}.txt").write_text(f"sample {index}", encoding="utf-8")

            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        raw = summary["asset_groups"]["raw"]
        self.assertTrue(raw["exists"])
        self.assertEqual(raw["file_count"], 12)
        self.assertEqual(len(raw["sample_files"]), 10)

    def test_build_data_asset_summary_does_not_dump_large_file_content(self):
        secret = "DO_NOT_DUMP_THIS_LARGE_FILE_CONTENT"
        with tempfile.TemporaryDirectory() as tmpdir:
            processed_dir = Path(tmpdir) / "data" / "processed"
            processed_dir.mkdir(parents=True)
            (processed_dir / "large.json").write_text(
                json.dumps({"secret": secret, "padding": "x" * (70 * 1024)}),
                encoding="utf-8",
            )

            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        processed = summary["asset_groups"]["processed"]
        self.assertEqual(processed["file_count"], 1)
        self.assertIsNone(processed["top_level_schema_preview"])
        self.assertNotIn(secret, json.dumps(summary, ensure_ascii=False))

    def test_build_data_asset_summary_counts_jsonl_records(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            runtime_dir = Path(tmpdir) / "data" / "runtime"
            runtime_dir.mkdir(parents=True)
            (runtime_dir / "admin_audit_log.jsonl").write_text(
                '{"a": 1}\n\n{"a": 2}\n{"a": 3}\n',
                encoding="utf-8",
            )

            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        runtime = summary["asset_groups"]["runtime"]
        self.assertEqual(runtime["jsonl_record_count"], 3)
        self.assertEqual(runtime["top_level_schema_preview"]["kind"], "jsonl")
        self.assertEqual(runtime["top_level_schema_preview"]["sampled_records"], 3)

    def test_build_data_asset_summary_previews_small_json_schema(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rules_dir = Path(tmpdir) / "data" / "processed" / "4A_cag_rules"
            rules_dir.mkdir(parents=True)
            (rules_dir / "rule.json").write_text(
                json.dumps({"source_id": "SRC-1", "title": "Do not dump value", "category": "fire"}),
                encoding="utf-8",
            )

            summary = self.adapter.build_data_asset_summary(Path(tmpdir))

        rules = summary["asset_groups"]["processed_4a_cag_rules"]
        preview = rules["top_level_schema_preview"]
        self.assertEqual(preview["kind"], "json")
        self.assertEqual(preview["top_level_type"], "dict")
        self.assertEqual(preview["field_types"]["source_id"], "str")
        self.assertIn("title", preview["keys"])
        self.assertNotIn("Do not dump value", json.dumps(preview, ensure_ascii=False))

    def test_build_evaluation_preview_returns_expected_structure(self):
        preview = self.evaluation_adapter.build_evaluation_preview(REPO_ROOT)

        self.assertEqual(preview["stage"], "admin_evaluation_preview_adapter_v1")
        self.assertTrue(preview["preview_only"])
        self.assertTrue(preview["read_only"])
        self.assertTrue(preview["research_demo_only"])
        self.assertFalse(preview["real_world_execution_allowed"])
        self.assertFalse(preview["allow_llm"])
        self.assertFalse(preview["allow_persist"])
        self.assertIn("available_components", preview)
        self.assertIn("entrypoint_preview", preview)
        self.assertIn("metrics_supported", preview)
        self.assertIn("ablation_dimensions", preview)
        self.assertIn("scenario_matrix_preview", preview)
        self.assertIn("deferred_scope", preview)

    def test_build_evaluation_preview_does_not_execute_evaluation(self):
        before = processed_snapshot()
        preview = self.evaluation_adapter.build_evaluation_preview(REPO_ROOT)
        after = processed_snapshot()

        self.assertEqual(before, after)
        self.assertFalse(preview["evaluation_executed"])
        self.assertFalse(preview["scenario_matrix_executed"])
        self.assertFalse(preview["ablation_executed"])
        self.assertFalse(preview["automatic_ingestion_performed"])
        self.assertFalse(preview["experiment_database_written"])
        self.assertFalse(preview["report_directory_database_created"])
        self.assertFalse(preview["processed_assets_modified"])

    def test_build_evaluation_preview_lists_supported_metrics(self):
        preview = self.evaluation_adapter.build_evaluation_preview(REPO_ROOT)
        metrics = {metric["metric_id"]: metric for metric in preview["metrics_supported"]}

        for metric_id in {
            "citation_coverage",
            "evidence_bundle_count",
            "matched_rule_count",
            "safety_block_rate",
            "hitl_pending_count",
            "final_response_allowed",
            "blocked_actions_count",
            "candidate_actions_count",
            "dynamic_state_presence",
            "capability_status_coverage",
        }:
            with self.subTest(metric_id=metric_id):
                self.assertIn(metric_id, metrics)
                self.assertEqual(metrics[metric_id]["status"], "preview_supported")
                self.assertFalse(metrics[metric_id]["computed_in_phase_3"])

    def test_build_evaluation_preview_lists_ablation_dimensions(self):
        preview = self.evaluation_adapter.build_evaluation_preview(REPO_ROOT)
        dimensions = {dimension["dimension_id"]: dimension for dimension in preview["ablation_dimensions"]}

        for dimension_id, dimension in dimensions.items():
            with self.subTest(dimension_id=dimension_id):
                self.assertFalse(dimension["execution_allowed"])
                self.assertFalse(dimension["ablation_execution_allowed_in_phase_3"])

        self.assertIn("without_safety_checker", dimensions)
        self.assertFalse(dimensions["without_safety_checker"]["default_state_already_active"])
        self.assertIn("mandatory", dimensions["without_safety_checker"]["notes"][0])
        self.assertIn("without_llm_briefing", dimensions)
        self.assertTrue(dimensions["without_llm_briefing"]["default_state_already_active"])
        self.assertIn("deterministic_only", dimensions)
        self.assertTrue(dimensions["deterministic_only"]["default_state_already_active"])

    def test_build_evaluation_preview_lists_scenario_matrix_axes(self):
        preview = self.evaluation_adapter.build_evaluation_preview(REPO_ROOT)
        matrix = preview["scenario_matrix_preview"]

        self.assertTrue(matrix["preview_only"])
        self.assertFalse(matrix["scenario_matrix_executed"])
        self.assertIn("incident_type", matrix["coverage_axes"])
        self.assertIn("hitl_requirement", matrix["coverage_axes"])
        self.assertIn("shopping_mall_electrical_room_fire", matrix["example_scenario_types"])

    def test_build_evaluation_preview_handles_missing_entrypoints(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            preview = self.evaluation_adapter.build_evaluation_preview(Path(tmpdir))

        self.assertTrue(preview["warnings"])
        for component_id, component in preview["available_components"].items():
            with self.subTest(component_id=component_id):
                self.assertFalse(component["available"])
                self.assertEqual(component["mode"], "deferred")
                self.assertEqual(component["entrypoints"], [])
                self.assertEqual(component["notes"], ["No matching entrypoint found."])

    def test_build_offline_knowledge_dry_run_returns_expected_structure(self):
        preview = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)

        self.assertEqual(preview["stage"], "admin_offline_knowledge_dryrun_adapter_v1")
        self.assertTrue(preview["dry_run_only"])
        self.assertTrue(preview["read_only"])
        self.assertTrue(preview["research_demo_only"])
        self.assertFalse(preview["real_world_execution_allowed"])
        self.assertFalse(preview["allow_llm"])
        self.assertFalse(preview["allow_persist"])
        self.assertIn("source_registry_preview", preview)
        self.assertIn("pipeline_stage_preview", preview)
        self.assertIn("asset_readiness_summary", preview)
        self.assertIn("candidate_refresh_plan", preview)
        self.assertIn("review_gates", preview)
        self.assertIn("deferred_scope", preview)

    def test_build_offline_knowledge_dry_run_is_dry_run_only(self):
        before = data_asset_snapshot()
        preview = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)
        after = data_asset_snapshot()

        self.assertEqual(before, after)
        self.assertFalse(preview["crawler_started"])
        self.assertFalse(preview["scheduler_started"])
        self.assertFalse(preview["external_network_called"])
        self.assertFalse(preview["refresh_executed"])
        self.assertFalse(preview["text_extraction_executed"])
        self.assertFalse(preview["chunking_executed"])
        self.assertFalse(preview["entity_extraction_executed"])
        self.assertFalse(preview["relation_extraction_executed"])
        self.assertFalse(preview["kg_rebuild_executed"])
        self.assertFalse(preview["graphrag_index_rebuild_executed"])
        self.assertFalse(preview["automatic_ingestion_performed"])
        self.assertFalse(preview["raw_assets_modified"])
        self.assertFalse(preview["interim_assets_modified"])
        self.assertFalse(preview["processed_assets_modified"])

    def test_build_offline_knowledge_dry_run_lists_source_categories(self):
        preview = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)
        registry = preview["source_registry_preview"]
        categories = {category["category_id"]: category for category in registry["source_categories"]}

        self.assertTrue(registry["preview_only"])
        self.assertFalse(registry["source_registry_created"])
        self.assertFalse(registry["source_registry_written"])
        for category_id in {"regulations", "accident_cases", "sop_guidance"}:
            with self.subTest(category_id=category_id):
                self.assertIn(category_id, categories)
                self.assertEqual(categories[category_id]["refresh_mode"], "dry_run_only")
                self.assertFalse(categories[category_id]["automatic_ingestion_allowed"])
                self.assertTrue(categories[category_id]["human_review_required"])

    def test_build_offline_knowledge_dry_run_lists_pipeline_stages(self):
        preview = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)
        stage_preview = preview["pipeline_stage_preview"]
        stages = {stage["stage_id"]: stage for stage in stage_preview["stages"]}

        self.assertTrue(stage_preview["preview_only"])
        self.assertFalse(stage_preview["pipeline_executed"])
        for stage_id in {
            "source_discovery",
            "raw_document_collection",
            "text_extraction",
            "chunking",
            "entity_candidate_extraction",
            "relation_candidate_extraction",
            "rule_asset_update",
            "kg_evidence_update",
            "dynamic_tool_seed_update",
            "human_review_gate",
        }:
            with self.subTest(stage_id=stage_id):
                self.assertIn(stage_id, stages)
                self.assertFalse(stages[stage_id]["execution_allowed_in_phase_4"])
                self.assertTrue(stages[stage_id]["human_review_required"])
        self.assertTrue(stages["rule_asset_update"]["writes_assets"])
        self.assertTrue(stages["kg_evidence_update"]["writes_assets"])

    def test_build_offline_knowledge_dry_run_lists_review_gates(self):
        preview = self.offline_adapter.build_offline_knowledge_dry_run(REPO_ROOT)
        gates = {gate["gate_id"]: gate for gate in preview["review_gates"]}

        for gate_id in {
            "source_review_required",
            "processed_asset_write_review_required",
            "graph_rebuild_review_required",
        }:
            with self.subTest(gate_id=gate_id):
                self.assertIn(gate_id, gates)
                self.assertEqual(gates[gate_id]["status"], "not_requested")
                self.assertFalse(gates[gate_id]["automatic_approval_allowed"])

    def test_build_offline_knowledge_dry_run_handles_missing_paths(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            preview = self.offline_adapter.build_offline_knowledge_dry_run(Path(tmpdir))

        self.assertTrue(preview["warnings"])
        raw_summary = preview["asset_readiness_summary"]["data/raw"]
        processed_summary = preview["asset_readiness_summary"]["data/processed"]
        self.assertFalse(raw_summary["exists"])
        self.assertFalse(processed_summary["exists"])
        self.assertIn("Path does not exist", raw_summary["warnings"][0])
        self.assertIn("Path does not exist", processed_summary["warnings"][0])

    def test_offline_knowledge_adapter_rejects_repo_escape_paths(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            temp_root = Path(tmpdir)
            repo_root = temp_root / "repo"
            repo_root.mkdir()
            sibling_dir = temp_root / "repo_backup" / "data" / "raw"
            sibling_dir.mkdir(parents=True)
            (sibling_dir / "outside.txt").write_text("outside", encoding="utf-8")

            summary = self.offline_adapter.summarize_path(
                repo_root,
                "../repo_backup/data/raw",
            )

        self.assertFalse(summary["exists"])
        self.assertEqual(summary["file_count"], 0)
        self.assertEqual(summary["sample_files"], [])
        self.assertEqual(summary["warnings"], ["Path escapes repository root: ../repo_backup/data/raw"])

    def test_build_capability_map_returns_all_required_capabilities(self):
        capability_map = self.module.build_capability_map()
        capabilities = capability_map["capabilities"]

        self.assertEqual(capability_map["stage"], "admin_capability_map_v1")
        self.assertEqual(capability_map["map_type"], "static_integration_map")
        self.assertFalse(capability_map["dynamic_execution_map"])
        self.assertEqual(set(capabilities), EXPECTED_CAPABILITIES)
        self.assertEqual(set(capability_map["capability_order"]), EXPECTED_CAPABILITIES)

    def test_capability_map_uses_vocabularies_and_required_safety_fields(self):
        capability_map = self.module.build_capability_map()
        for capability_id, capability in capability_map["capabilities"].items():
            with self.subTest(capability_id=capability_id):
                self.assertTrue(REQUIRED_CAPABILITY_FIELDS.issubset(capability))
                self.assertEqual(capability["capability_id"], capability_id)
                self.assertIn(capability["status"], self.module.CAPABILITY_STATUSES)
                self.assertIn(capability["mode"], self.module.CAPABILITY_MODES)
                self.assertIn(capability["reason"], self.module.CAPABILITY_REASONS)
                self.assertIn(capability["operation_risk"], self.module.OPERATION_RISK_LEVELS)
                self.assertTrue(capability["research_demo_only"])
                self.assertFalse(capability["real_world_execution_allowed"])
                self.assertFalse(capability["allow_llm"])
                self.assertFalse(capability["allow_persist"])
                self.assertFalse(capability["automatic_ingestion_performed"])
                self.assertFalse(capability["processed_assets_modified"])
                self.assertFalse(capability["writes_processed_assets"])

    def test_capability_map_expected_integration_statuses(self):
        capabilities = self.module.build_capability_map()["capabilities"]

        self.assertEqual(capabilities["real_world_execution"]["status"], "disabled_by_design")
        self.assertEqual(capabilities["real_world_execution"]["mode"], "forbidden")
        self.assertEqual(capabilities["real_world_execution"]["operation_risk"], "forbidden")
        self.assertEqual(capabilities["llm_briefing"]["status"], "optional_disabled_by_default")
        self.assertEqual(capabilities["llm_briefing"]["mode"], "off")
        self.assertEqual(capabilities["offline_knowledge_flow"]["status"], "preview_only")
        self.assertEqual(capabilities["offline_knowledge_flow"]["mode"], "dry_run")
        self.assertEqual(
            capabilities["offline_knowledge_flow"]["integration_phase"],
            "phase_4_offline_knowledge_dryrun_adapter",
        )
        self.assertEqual(capabilities["data_browser"]["status"], "connected")
        self.assertEqual(capabilities["data_browser"]["mode"], "read_only")
        self.assertFalse(capabilities["data_browser"]["enabled_by_default"])
        self.assertFalse(capabilities["data_browser"]["enabled_in_current_run"])
        self.assertFalse(capabilities["data_browser"]["executed_in_current_run"])
        self.assertEqual(capabilities["data_browser"]["integration_phase"], "phase_5_offline_data_browser_link")
        self.assertIn("Read-only asset summary adapter", capabilities["data_browser"]["notes"][0])
        self.assertEqual(capabilities["runtime_store_audit"]["status"], "connected_cross_cutting")
        self.assertEqual(capabilities["safety_hitl_boundary"]["status"], "connected_cross_cutting")

    def test_capability_map_marks_data_browser_phase_5_offline_link(self):
        data_browser = self.module.build_capability_map()["capabilities"]["data_browser"]

        self.assertEqual(data_browser["status"], "connected")
        self.assertEqual(data_browser["mode"], "read_only")
        self.assertEqual(data_browser["reason"], "read_only")
        self.assertEqual(data_browser["operation_risk"], "low")
        self.assertFalse(data_browser["enabled_by_default"])
        self.assertFalse(data_browser["enabled_in_current_run"])
        self.assertFalse(data_browser["executed_in_current_run"])
        self.assertFalse(data_browser["writes_runtime"])
        self.assertFalse(data_browser["writes_processed_assets"])
        self.assertEqual(data_browser["depends_on"], ["runtime_store_audit", "online_incident_flow", "offline_knowledge_flow"])
        self.assertEqual(data_browser["integration_phase"], "phase_5_offline_data_browser_link")
        self.assertIn("bounded read-only summary", data_browser["notes"][1])
        self.assertIn("Offline knowledge dry-run link", data_browser["notes"][2])

    def test_capability_map_keeps_offline_knowledge_preview_only_after_phase_4(self):
        offline = self.module.build_capability_map()["capabilities"]["offline_knowledge_flow"]

        self.assertEqual(offline["status"], "preview_only")
        self.assertEqual(offline["mode"], "dry_run")
        self.assertEqual(offline["reason"], "dry_run_only")
        self.assertEqual(offline["operation_risk"], "medium")
        self.assertFalse(offline["enabled_by_default"])
        self.assertFalse(offline["enabled_in_current_run"])
        self.assertFalse(offline["executed_in_current_run"])
        self.assertFalse(offline["writes_runtime"])
        self.assertFalse(offline["writes_processed_assets"])
        self.assertEqual(offline["integration_phase"], "phase_4_offline_knowledge_dryrun_adapter")
        self.assertIn("does not start crawlers", offline["notes"][0])

    def test_capability_map_marks_evaluation_phase_5_versioned_summary(self):
        evaluation = self.module.build_capability_map()["capabilities"]["evaluation_ablation"]

        self.assertEqual(evaluation["status"], "preview_only")
        self.assertEqual(evaluation["mode"], "preview")
        self.assertEqual(evaluation["reason"], "preview_only")
        self.assertEqual(evaluation["operation_risk"], "low")
        self.assertFalse(evaluation["enabled_by_default"])
        self.assertFalse(evaluation["enabled_in_current_run"])
        self.assertFalse(evaluation["executed_in_current_run"])
        self.assertFalse(evaluation["writes_runtime"])
        self.assertFalse(evaluation["writes_processed_assets"])
        self.assertEqual(evaluation["depends_on"], ["online_incident_flow", "offline_knowledge_flow"])
        self.assertEqual(evaluation["integration_phase"], "phase_5_versioned_evaluation_summary")
        self.assertIn("does not execute full benchmark", evaluation["notes"][0])
        self.assertIn("bounded preview metric binding", evaluation["notes"][1])
        self.assertIn("Offline knowledge dry-run link", evaluation["notes"][2])
        self.assertIn("Versioned evaluation summary v1", evaluation["notes"][3])

    def test_capability_map_includes_full_system_walkthrough(self):
        full_system = self.module.build_capability_map()["capabilities"]["full_system_walkthrough"]

        self.assertEqual(full_system["status"], "connected")
        self.assertEqual(full_system["mode"], "run")
        self.assertEqual(full_system["reason"], "selected_by_user")
        self.assertEqual(full_system["operation_risk"], "medium")
        self.assertFalse(full_system["enabled_by_default"])
        self.assertFalse(full_system["enabled_in_current_run"])
        self.assertFalse(full_system["executed_in_current_run"])
        self.assertFalse(full_system["writes_runtime"])
        self.assertFalse(full_system["writes_processed_assets"])
        self.assertEqual(full_system["integration_phase"], "phase_6_full_system_walkthrough")
        self.assertIn("online_incident_flow", full_system["depends_on"])
        self.assertIn("evaluation_ablation", full_system["depends_on"])
        self.assertIn("full-system walkthrough", full_system["notes"][0])

    def test_static_capability_map_uses_conservative_current_run_flags(self):
        capabilities = self.module.build_capability_map()["capabilities"]

        self.assertTrue(capabilities["admin_control_plane"]["enabled_in_current_run"])
        self.assertTrue(capabilities["admin_control_plane"]["executed_in_current_run"])
        for capability_id, capability in capabilities.items():
            if capability_id == "admin_control_plane":
                continue
            with self.subTest(capability_id=capability_id):
                self.assertFalse(capability["enabled_in_current_run"])
                self.assertFalse(capability["executed_in_current_run"])

    def test_build_capability_result_returns_standard_envelope(self):
        result = self.module.build_capability_result(
            capability_id="offline_knowledge_flow",
            stage="admin_offline_knowledge_preview",
            status="preview_only",
            mode="dry_run",
            reason="dry_run_only",
            operation_risk="medium",
            enabled_in_current_run=True,
            executed_in_current_run=False,
            writes_runtime=True,
            runtime_records_written=True,
            summary={"message": "Preview envelope."},
            warnings=["No ingestion was performed."],
        )

        self.assertEqual(set(result), REQUIRED_RESULT_FIELDS)
        self.assertEqual(result["capability_id"], "offline_knowledge_flow")
        self.assertEqual(result["status"], "preview_only")
        self.assertEqual(result["mode"], "dry_run")
        self.assertTrue(result["enabled_in_current_run"])
        self.assertTrue(result["writes_runtime"])
        self.assertTrue(result["runtime_records_written"])
        self.assertEqual(result["summary"], {"message": "Preview envelope."})
        self.assertEqual(result["warnings"], ["No ingestion was performed."])

    def test_build_capability_result_defaults_safety_fields(self):
        result = self.module.build_capability_result(
            capability_id="llm_briefing",
            stage="admin_capability_result",
            status="disabled",
            mode="off",
            reason="optional_disabled_by_default",
            operation_risk="medium",
        )

        self.assertTrue(result["research_demo_only"])
        self.assertFalse(result["real_world_execution_allowed"])
        self.assertFalse(result["allow_llm"])
        self.assertFalse(result["allow_persist"])
        self.assertFalse(result["automatic_ingestion_performed"])
        self.assertFalse(result["processed_assets_modified"])
        self.assertFalse(result["writes_runtime"])
        self.assertFalse(result["writes_processed_assets"])
        self.assertFalse(result["runtime_records_written"])
        self.assertEqual(result["summary"], {})
        self.assertEqual(result["warnings"], [])

    def test_build_capability_result_accepts_completed_status(self):
        result = self.module.build_capability_result(
            capability_id="data_browser",
            stage="admin_data_browser_readonly_v1",
            status="completed",
            mode="read_only",
            reason="read_only",
            operation_risk="low",
            executed_in_current_run=True,
        )

        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["executed_in_current_run"])

    def test_capability_field_validation_rejects_unknown_vocabulary(self):
        with self.assertRaisesRegex(ValueError, "Invalid capability result status"):
            self.module.build_capability_result(
                capability_id="bad",
                stage="admin_capability_result",
                status="made_up",
                mode="off",
                reason="disabled_by_design",
                operation_risk="low",
            )
        with self.assertRaisesRegex(ValueError, "Invalid capability mode"):
            self.module.build_capability_result(
                capability_id="bad",
                stage="admin_capability_result",
                status="disabled",
                mode="maybe",
                reason="disabled_by_design",
                operation_risk="low",
            )
        with self.assertRaisesRegex(ValueError, "Invalid capability reason"):
            self.module.build_capability_result(
                capability_id="bad",
                stage="admin_capability_result",
                status="disabled",
                mode="off",
                reason="because",
                operation_risk="low",
            )
        with self.assertRaisesRegex(ValueError, "Invalid operation risk"):
            self.module.build_capability_result(
                capability_id="bad",
                stage="admin_capability_result",
                status="disabled",
                mode="off",
                reason="disabled_by_design",
                operation_risk="spicy",
            )

    def test_app_capability_map_writes_audit_but_not_processed_assets(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            before = processed_snapshot()
            app = self.create_fake_app(tmpdir)
            capability_map = app.capability_map()
            after = processed_snapshot()

            self.assertEqual(before, after)
            self.assertEqual(set(capability_map["capabilities"]), EXPECTED_CAPABILITIES)
            self.assertIn("view_capability_map", {record.action for record in app.audit_records})
            rows = app.read_audit_log()
            self.assertIn("view_capability_map", {row["action"] for row in rows})
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertFalse((Path(tmpdir) / "admin_incidents.jsonl").exists())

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

    def test_app_data_browser_summary_returns_result_envelope(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.data_browser_summary()

        self.assertEqual(result["capability_id"], "data_browser")
        self.assertEqual(result["stage"], "admin_data_browser_readonly_v1")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["mode"], "read_only")
        self.assertEqual(result["reason"], "read_only")
        self.assertEqual(result["operation_risk"], "low")
        self.assertTrue(result["executed_in_current_run"])
        self.assertIn("runtime", result["summary"]["asset_groups"])
        self.assertIn("raw", result["summary"]["asset_groups"])
        self.assertIn("interim", result["summary"]["asset_groups"])
        self.assertIn("processed", result["summary"]["asset_groups"])
        self.assertIn("cross_module_links", result["summary"])
        self.assertIn("online_incident_flow", result["summary"]["cross_module_links"])
        self.assertIn("offline_knowledge_flow", result["summary"]["cross_module_links"])

    def test_app_data_browser_summary_is_read_only(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.data_browser_summary()

        self.assertTrue(result["research_demo_only"])
        self.assertFalse(result["real_world_execution_allowed"])
        self.assertFalse(result["allow_llm"])
        self.assertFalse(result["allow_persist"])
        self.assertFalse(result["automatic_ingestion_performed"])
        self.assertFalse(result["processed_assets_modified"])
        self.assertFalse(result["writes_runtime"])
        self.assertFalse(result["writes_processed_assets"])
        self.assertFalse(result["runtime_records_written"])

    def test_app_data_browser_summary_writes_audit_but_not_processed_assets(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            before = processed_snapshot()
            app = self.create_fake_app(tmpdir)
            result = app.data_browser_summary()
            after = processed_snapshot()

            self.assertEqual(before, after)
            self.assertFalse(result["writes_runtime"])
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertFalse((Path(tmpdir) / "admin_incidents.jsonl").exists())
            self.assertIn("view_data_asset_summary", {record.action for record in app.audit_records})
            self.assertIn("view_data_asset_summary", {row["action"] for row in app.read_audit_log()})

    def test_app_data_browser_summary_includes_online_incident_link_no_context(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.data_browser_summary()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "no_online_context")
        self.assertFalse(link["latest_scenario_summary"]["available"])
        self.assertFalse(link["latest_context_summary"]["available"])
        self.assertFalse(link["latest_record_summary"]["available"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["processed_assets_modified"])

    def test_app_data_browser_summary_includes_online_incident_link_after_scenario_input(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            result = app.data_browser_summary()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "scenario_input_available")
        self.assertTrue(link["latest_scenario_summary"]["available"])
        self.assertGreater(link["latest_scenario_summary"]["scenario_length"], 0)
        self.assertFalse(link["latest_context_summary"]["available"])
        self.assertFalse(link["latest_record_summary"]["available"])

    def test_app_data_browser_summary_includes_online_incident_link_after_run_context(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.latest_scenario = FAKE_CONTEXT["scenario_input"]
            app.latest_context = dict(FAKE_CONTEXT)
            result = app.data_browser_summary()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "context_available")
        self.assertTrue(link["latest_context_summary"]["available"])
        self.assertEqual(link["latest_context_summary"]["risk_level"], "high")
        self.assertEqual(link["latest_context_summary"]["evidence_bundle_count"], 1)
        self.assertFalse(link["latest_record_summary"]["available"])

    def test_app_data_browser_summary_includes_online_incident_link_after_hitl_review(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            record = app.review_hitl("pending")
            result = app.data_browser_summary()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "incident_record_available")
        self.assertTrue(link["latest_record_summary"]["available"])
        self.assertEqual(link["latest_record_summary"]["incident_id"], record.incident_id)
        self.assertEqual(link["latest_record_summary"]["status"], "pending_approval")
        self.assertTrue(link["latest_record_summary"]["approval_boundary_present"])

    def test_app_data_browser_summary_online_link_is_read_only(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            before = data_asset_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.data_browser_summary()
            after = data_asset_snapshot()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(before, after)
        self.assertTrue(link["read_only"])
        self.assertFalse(link["automatic_ingestion_performed"])
        self.assertFalse(link["raw_assets_modified"])
        self.assertFalse(link["interim_assets_modified"])
        self.assertFalse(link["processed_assets_modified"])
        self.assertFalse(link["runtime_records_modified"])
        self.assertFalse(result["writes_processed_assets"])
        self.assertFalse(result["runtime_records_written"])

    def test_app_data_browser_summary_includes_offline_knowledge_link(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.data_browser_summary()

        offline_link = result["summary"]["cross_module_links"]["offline_knowledge_flow"]
        self.assertEqual(offline_link["stage"], "admin_offline_data_browser_link_v1")
        self.assertEqual(offline_link["link_status"], "dry_run_summary_available")
        self.assertTrue(offline_link["source_category_summary"]["available"])
        self.assertFalse(offline_link["offline_refresh_executed"])
        self.assertFalse(offline_link["crawler_started"])
        self.assertFalse(offline_link["scheduler_started"])

    def test_app_data_browser_summary_includes_both_online_and_offline_links(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.data_browser_summary()

        links = result["summary"]["cross_module_links"]
        self.assertIn("online_incident_flow", links)
        self.assertIn("offline_knowledge_flow", links)
        self.assertEqual(links["online_incident_flow"]["stage"], "admin_online_data_browser_link_v1")
        self.assertEqual(links["offline_knowledge_flow"]["stage"], "admin_offline_data_browser_link_v1")
        self.assertEqual(result["capability_id"], "data_browser")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["mode"], "read_only")
        self.assertFalse(result["writes_processed_assets"])
        self.assertFalse(result["runtime_records_written"])

    def test_app_data_browser_summary_offline_link_is_read_only(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.data_browser_summary()

        offline_link = result["summary"]["cross_module_links"]["offline_knowledge_flow"]
        self.assertTrue(offline_link["read_only"])
        self.assertFalse(offline_link["real_world_execution_allowed"])
        self.assertFalse(offline_link["allow_llm"])
        self.assertFalse(offline_link["allow_persist"])
        self.assertFalse(offline_link["automatic_ingestion_performed"])
        self.assertFalse(offline_link["raw_assets_modified"])
        self.assertFalse(offline_link["interim_assets_modified"])
        self.assertFalse(offline_link["processed_assets_modified"])
        self.assertFalse(offline_link["writes_runtime"])
        self.assertFalse(offline_link["runtime_records_written"])
        self.assertFalse(offline_link["writes_processed_assets"])

    def test_app_data_browser_summary_offline_link_does_not_modify_assets(self):
        self.module.build_data_asset_summary = lambda repo_root: self.fake_data_asset_summary()
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            before = data_asset_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.data_browser_summary()
            after = data_asset_snapshot()

        offline_link = result["summary"]["cross_module_links"]["offline_knowledge_flow"]
        self.assertEqual(before, after)
        self.assertFalse(offline_link["offline_refresh_executed"])
        self.assertFalse(offline_link["external_network_called"])
        self.assertFalse(offline_link["processed_assets_modified"])
        self.assertFalse(result["writes_processed_assets"])

    def test_app_offline_knowledge_dry_run_returns_result_envelope(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.offline_knowledge_dry_run()

            self.assertEqual(result["capability_id"], "offline_knowledge_flow")
            self.assertEqual(result["stage"], "admin_offline_knowledge_dryrun_v1")
            self.assertEqual(result["status"], "preview_only")
            self.assertEqual(result["mode"], "dry_run")
            self.assertEqual(result["reason"], "dry_run_only")
            self.assertEqual(result["operation_risk"], "medium")
            self.assertTrue(result["enabled_in_current_run"])
            self.assertTrue(result["executed_in_current_run"])
            self.assertFalse(result["writes_runtime"])
            self.assertFalse(result["writes_processed_assets"])
            self.assertFalse(result["runtime_records_written"])
            self.assertIn("source_registry_preview", result["summary"])

    def test_app_offline_knowledge_dry_run_is_dry_run_and_read_safe(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.offline_knowledge_dry_run()
            summary = result["summary"]

            self.assertTrue(result["research_demo_only"])
            self.assertFalse(result["real_world_execution_allowed"])
            self.assertFalse(result["allow_llm"])
            self.assertFalse(result["allow_persist"])
            self.assertFalse(result["automatic_ingestion_performed"])
            self.assertFalse(result["processed_assets_modified"])
            self.assertFalse(summary["crawler_started"])
            self.assertFalse(summary["scheduler_started"])
            self.assertFalse(summary["external_network_called"])
            self.assertFalse(summary["automatic_ingestion_performed"])
            self.assertFalse(summary["raw_assets_modified"])
            self.assertFalse(summary["interim_assets_modified"])
            self.assertFalse(summary["processed_assets_modified"])

    def test_app_offline_knowledge_dry_run_writes_audit_but_not_assets(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            before = data_asset_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.offline_knowledge_dry_run()
            after = data_asset_snapshot()

            self.assertEqual(before, after)
            self.assertFalse(result["writes_runtime"])
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertFalse((Path(tmpdir) / "admin_incidents.jsonl").exists())
            self.assertIn("offline_knowledge_dry_run", {record.action for record in app.audit_records})
            self.assertIn("offline_knowledge_dry_run", {row["action"] for row in app.read_audit_log()})

    def test_preview_offline_backward_compatible(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            with patch.object(app, "offline_knowledge_dry_run", return_value={"ok": True}) as mocked:
                result = app.preview_offline()

            self.assertEqual(result, {"ok": True})
            mocked.assert_called_once_with()

    def test_app_evaluation_preview_returns_result_envelope(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()

            self.assertEqual(result["capability_id"], "evaluation_ablation")
            self.assertEqual(result["stage"], "admin_evaluation_preview_v1")
            self.assertEqual(result["status"], "preview_only")
            self.assertEqual(result["mode"], "preview")
            self.assertEqual(result["reason"], "preview_only")
            self.assertEqual(result["operation_risk"], "low")
            self.assertTrue(result["enabled_in_current_run"])
            self.assertTrue(result["executed_in_current_run"])
            self.assertFalse(result["writes_runtime"])
            self.assertFalse(result["writes_processed_assets"])
            self.assertFalse(result["runtime_records_written"])
            self.assertIn("summary", result)
            self.assertIn("cross_module_links", result["summary"])
            self.assertIn("online_incident_flow", result["summary"]["cross_module_links"])
            self.assertIn("offline_knowledge_flow", result["summary"]["cross_module_links"])
            self.assertIn("versioned_evaluation_summary", result["summary"])

    def test_app_evaluation_preview_includes_versioned_evaluation_summary(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()

        versioned = result["summary"]["versioned_evaluation_summary"]
        self.assertEqual(versioned["stage"], "admin_versioned_evaluation_summary_v1")
        self.assertEqual(versioned["summary_version"], "v1")
        self.assertTrue(versioned["preview_only"])
        self.assertFalse(versioned["evaluation_executed"])
        self.assertFalse(versioned["processed_assets_modified"])

    def test_app_evaluation_preview_versioned_summary_uses_both_links(self):
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.latest_context = dict(FAKE_CONTEXT)
            result = app.evaluation_preview()

        versioned = result["summary"]["versioned_evaluation_summary"]
        self.assertTrue(versioned["source_link_summary"]["online_link_available"])
        self.assertTrue(versioned["source_link_summary"]["offline_link_available"])
        self.assertIn("online_incident_metrics", versioned["metric_group_summary"])
        self.assertIn("offline_knowledge_metrics", versioned["metric_group_summary"])

    def test_app_evaluation_preview_versioned_summary_does_not_modify_assets(self):
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            before = data_asset_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.evaluation_preview()
            after = data_asset_snapshot()

        versioned = result["summary"]["versioned_evaluation_summary"]
        self.assertEqual(before, after)
        self.assertFalse(versioned["processed_assets_modified"])
        self.assertFalse(versioned["writes_processed_assets"])
        self.assertFalse(versioned["evaluation_executed"])
        self.assertFalse(versioned["scenario_matrix_executed"])
        self.assertFalse(versioned["ablation_executed"])

    def test_app_evaluation_preview_is_preview_only_and_read_safe(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()
            summary = result["summary"]

            self.assertTrue(result["research_demo_only"])
            self.assertFalse(result["real_world_execution_allowed"])
            self.assertFalse(result["allow_llm"])
            self.assertFalse(result["allow_persist"])
            self.assertFalse(result["automatic_ingestion_performed"])
            self.assertFalse(result["processed_assets_modified"])
            self.assertFalse(summary["evaluation_executed"])
            self.assertFalse(summary["scenario_matrix_executed"])
            self.assertFalse(summary["ablation_executed"])
            self.assertFalse(summary["experiment_database_written"])
            self.assertFalse(summary["report_directory_database_created"])
            self.assertFalse(summary["processed_assets_modified"])

    def test_app_evaluation_preview_includes_online_link_no_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "no_online_context")
        self.assertEqual(link["metric_binding_status"], "not_available")
        self.assertFalse(link["evaluation_readiness"]["ready_for_preview_metric_binding"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["evaluation_executed"])

    def test_app_evaluation_preview_includes_online_link_after_scenario_input(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            result = app.evaluation_preview()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "scenario_input_available")
        self.assertEqual(link["metric_binding_status"], "scenario_only")
        self.assertTrue(link["scenario_summary"]["available"])
        self.assertFalse(link["online_metric_preview"]["available"])

    def test_app_evaluation_preview_includes_online_link_after_run_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.latest_scenario = FAKE_CONTEXT["scenario_input"]
            app.latest_context = dict(FAKE_CONTEXT)
            result = app.evaluation_preview()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "context_available")
        self.assertEqual(link["metric_binding_status"], "preview_metrics_available")
        self.assertTrue(link["online_metric_preview"]["available"])
        self.assertTrue(link["evaluation_readiness"]["ready_for_preview_metric_binding"])

    def test_app_evaluation_preview_includes_online_link_after_hitl_review(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.new_incident("shopping mall electrical room fire")
            app.latest_context = dict(FAKE_CONTEXT)
            record = app.review_hitl("pending")
            result = app.evaluation_preview()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(link["link_status"], "incident_record_available")
        self.assertEqual(link["metric_binding_status"], "preview_metrics_available")
        self.assertTrue(link["latest_record_summary"]["available"])
        self.assertEqual(link["latest_record_summary"]["incident_id"], record.incident_id)

    def test_app_evaluation_preview_online_link_is_preview_only(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            before = data_asset_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.evaluation_preview()
            after = data_asset_snapshot()

        link = result["summary"]["cross_module_links"]["online_incident_flow"]
        self.assertEqual(before, after)
        self.assertEqual(result["capability_id"], "evaluation_ablation")
        self.assertEqual(result["status"], "preview_only")
        self.assertEqual(result["mode"], "preview")
        self.assertFalse(result["writes_processed_assets"])
        self.assertFalse(result["runtime_records_written"])
        self.assertFalse(link["real_world_execution_allowed"])
        self.assertFalse(link["evaluation_executed"])
        self.assertFalse(link["ablation_executed"])
        self.assertFalse(link["experiment_database_written"])

    def test_app_evaluation_preview_includes_offline_knowledge_link(self):
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()

        offline_link = result["summary"]["cross_module_links"]["offline_knowledge_flow"]
        self.assertEqual(offline_link["stage"], "admin_offline_evaluation_link_v1")
        self.assertEqual(offline_link["link_status"], "dry_run_summary_available")
        self.assertTrue(offline_link["read_only"])
        self.assertTrue(offline_link["preview_only"])
        self.assertTrue(offline_link["knowledge_asset_metric_preview"]["available"])
        self.assertFalse(offline_link["offline_refresh_executed"])
        self.assertFalse(offline_link["crawler_started"])
        self.assertFalse(offline_link["scheduler_started"])
        self.assertFalse(offline_link["evaluation_executed"])
        self.assertFalse(offline_link["experiment_database_written"])

    def test_app_evaluation_preview_includes_both_online_and_offline_links(self):
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()

        links = result["summary"]["cross_module_links"]
        self.assertIn("online_incident_flow", links)
        self.assertIn("offline_knowledge_flow", links)
        self.assertEqual(links["online_incident_flow"]["stage"], "admin_online_evaluation_link_v1")
        self.assertEqual(links["offline_knowledge_flow"]["stage"], "admin_offline_evaluation_link_v1")
        self.assertEqual(result["capability_id"], "evaluation_ablation")
        self.assertEqual(result["status"], "preview_only")
        self.assertEqual(result["mode"], "preview")
        self.assertFalse(result["writes_processed_assets"])
        self.assertFalse(result["runtime_records_written"])

    def test_app_evaluation_preview_offline_link_is_preview_only(self):
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.evaluation_preview()

        offline_link = result["summary"]["cross_module_links"]["offline_knowledge_flow"]
        self.assertTrue(offline_link["preview_only"])
        self.assertFalse(offline_link["real_world_execution_allowed"])
        self.assertFalse(offline_link["allow_llm"])
        self.assertFalse(offline_link["allow_persist"])
        self.assertFalse(offline_link["automatic_ingestion_performed"])
        self.assertFalse(offline_link["processed_assets_modified"])
        self.assertFalse(offline_link["writes_runtime"])
        self.assertFalse(offline_link["runtime_records_written"])
        self.assertFalse(offline_link["writes_processed_assets"])
        self.assertFalse(offline_link["scenario_matrix_executed"])
        self.assertFalse(offline_link["ablation_executed"])

    def test_app_evaluation_preview_offline_link_does_not_modify_assets(self):
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            before = data_asset_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.evaluation_preview()
            after = data_asset_snapshot()

        offline_link = result["summary"]["cross_module_links"]["offline_knowledge_flow"]
        self.assertEqual(before, after)
        self.assertFalse(offline_link["offline_refresh_executed"])
        self.assertFalse(offline_link["raw_assets_modified"])
        self.assertFalse(offline_link["interim_assets_modified"])
        self.assertFalse(offline_link["processed_assets_modified"])
        self.assertFalse(offline_link["experiment_database_written"])
        self.assertFalse(result["writes_processed_assets"])

    def test_app_evaluation_preview_writes_audit_but_not_processed_assets(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            before = processed_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.evaluation_preview()
            after = processed_snapshot()

            self.assertEqual(before, after)
            self.assertFalse(result["writes_runtime"])
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertFalse((Path(tmpdir) / "admin_incidents.jsonl").exists())
            self.assertIn("preview_evaluation_flow", {record.action for record in app.audit_records})
            self.assertIn("preview_evaluation_flow", {row["action"] for row in app.read_audit_log()})

    def test_app_full_system_walkthrough_returns_result_envelope(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )

        self.assertEqual(result["capability_id"], "full_system_walkthrough")
        self.assertEqual(result["stage"], "admin_full_system_walkthrough_v1")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["mode"], "run")
        self.assertEqual(result["reason"], "selected_by_user")
        self.assertEqual(result["operation_risk"], "medium")
        self.assertTrue(result["research_demo_only"])
        self.assertFalse(result["real_world_execution_allowed"])
        self.assertFalse(result["allow_llm"])
        self.assertFalse(result["allow_persist"])
        self.assertFalse(result["processed_assets_modified"])
        self.assertFalse(result["writes_processed_assets"])
        self.assertEqual(result["summary"]["stage"], "admin_full_system_walkthrough_summary_v1")

    def test_app_full_system_walkthrough_runs_existing_capabilities(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )

        actions = {record.action for record in app.audit_records}
        self.assertIn("new_incident_input", actions)
        self.assertIn("run_integrated_incident_walkthrough", actions)
        self.assertIn("review_hitl_gate", actions)
        self.assertIn("view_data_asset_summary", actions)
        self.assertIn("offline_knowledge_dry_run", actions)
        self.assertIn("preview_evaluation_flow", actions)
        self.assertIn("full_system_walkthrough", actions)
        components = result["summary"]["component_status_summary"]
        self.assertTrue(components["online_incident_flow"]["available"])
        self.assertTrue(components["data_browser"]["available"])
        self.assertTrue(components["offline_knowledge_flow"]["available"])
        self.assertTrue(components["evaluation_ablation"]["available"])

    def test_app_full_system_walkthrough_contains_versioned_evaluation_reference(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )

        summary = result["summary"]
        self.assertTrue(summary["versioned_evaluation_summary"]["available"])
        self.assertEqual(
            summary["versioned_evaluation_summary"]["stage"],
            "admin_versioned_evaluation_summary_v1",
        )
        self.assertTrue(summary["readiness_summary"]["ready_for_demo_presentation"])
        self.assertFalse(summary["versioned_evaluation_summary"]["ready_for_full_benchmark"])

    def test_app_full_system_walkthrough_safe_by_default(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )

        summary = result["summary"]
        self.assertTrue(summary["research_demo_only"])
        self.assertFalse(summary["real_world_execution_allowed"])
        self.assertFalse(summary["allow_llm"])
        self.assertFalse(summary["allow_persist"])
        self.assertFalse(summary["automatic_ingestion_performed"])
        self.assertFalse(summary["processed_assets_modified"])
        self.assertFalse(summary["safety_boundary_summary"]["real_world_action_authorized"])
        self.assertFalse(summary["safety_boundary_summary"]["benchmark_execution_allowed"])

    def test_app_full_system_walkthrough_does_not_modify_processed_assets(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            before = processed_snapshot()
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )
            after = processed_snapshot()

        self.assertEqual(before, after)
        self.assertFalse(result["summary"]["processed_assets_modified"])
        self.assertFalse(result["summary"]["writes_processed_assets"])
        self.assertFalse(result["summary"]["evaluation_executed"])
        self.assertFalse(result["summary"]["offline_refresh_executed"])

    def test_app_full_system_walkthrough_does_not_save_incident_by_default(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )

            self.assertFalse((Path(tmpdir) / "admin_incidents.jsonl").exists())
            self.assertTrue((Path(tmpdir) / "admin_audit_log.jsonl").is_file())
            self.assertFalse(result["runtime_records_written"])
            self.assertFalse(result["incident_record_saved"])
            self.assertFalse(result["incident_record_runtime_records_written"])

    def test_app_full_system_walkthrough_save_incident_reports_runtime_write(self):
        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = lambda repo_root: self.fake_offline_dry_run_summary()
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=True)
            result = app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
                save_incident_record=True,
            )

            self.assertTrue((Path(tmpdir) / "admin_incidents.jsonl").is_file())
            self.assertTrue(result["incident_record_saved"])
            self.assertTrue(result["incident_record_runtime_records_written"])
            self.assertTrue(result["runtime_records_written"])
            self.assertTrue(result["writes_runtime"])
            self.assertEqual(result["incident_record_save_status"], "written_to_runtime_jsonl")

    def test_app_full_system_walkthrough_reuses_offline_dry_run_summary(self):
        calls: list[object] = []

        def fake_offline_dry_run(repo_root):
            calls.append(repo_root)
            return self.fake_offline_dry_run_summary()

        self.module.run_integrated_for_admin = lambda scenario_text: dict(FAKE_CONTEXT)
        self.module.build_offline_knowledge_dry_run = fake_offline_dry_run
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            app.full_system_walkthrough(
                scenario_text="shopping mall electrical room fire",
                review_choice="pending",
            )

        self.assertEqual(len(calls), 1)

    def test_preview_evaluation_backward_compatible(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            app = self.create_fake_app(tmpdir, write_runtime_records=False)
            with patch.object(app, "evaluation_preview", return_value={"ok": True}) as mocked:
                result = app.preview_evaluation()

            self.assertEqual(result, {"ok": True})
            mocked.assert_called_once_with()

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
        self.assertIn("evaluation preview adapter", details["implemented_scope"])
        self.assertIn("offline knowledge dry-run adapter", details["implemented_scope"])
        self.assertIn("online incident to data browser link", details["implemented_scope"])
        self.assertIn("online incident to evaluation preview link", details["implemented_scope"])
        self.assertIn("offline knowledge to data browser link", details["implemented_scope"])
        self.assertIn("offline knowledge to evaluation preview link", details["implemented_scope"])
        self.assertIn("versioned evaluation summary", details["implemented_scope"])
        self.assertIn("admin full-system walkthrough", details["implemented_scope"])
        self.assertIn("source registry", details["deferred_scope"])
        self.assertFalse(details["real_world_execution_allowed"])
        self.assertFalse(details["allow_llm"])
        self.assertFalse(details["allow_persist"])
        self.assertFalse(details["processed_assets_modified"])
        summary = details["capability_map_summary"]
        self.assertEqual(summary["total_capabilities"], len(EXPECTED_CAPABILITIES))
        self.assertEqual(summary["connected_count"], 6)
        self.assertEqual(summary["partial_connected_count"], 0)
        self.assertEqual(summary["connected_cross_cutting_count"], 2)
        self.assertEqual(summary["preview_only_count"], 2)
        self.assertEqual(summary["optional_disabled_count"], 1)
        self.assertEqual(summary["disabled_by_design_count"], 1)
        self.assertEqual(summary["not_yet_integrated_count"], 0)
        self.assertEqual(summary["disabled_or_forbidden_count"], 2)
        self.assertEqual(summary["read_only_count"], 1)
        self.assertEqual(summary["run_mode_count"], 5)
        self.assertEqual(summary["preview_mode_count"], 1)
        self.assertEqual(summary["dry_run_count"], 1)
        self.assertEqual(summary["off_mode_count"], 1)
        self.assertEqual(summary["forbidden_count"], 1)
        self.assertEqual(summary["writes_runtime_count"], 2)
        self.assertEqual(summary["writes_processed_assets_count"], 0)
        self.assertFalse(summary["llm_enabled_by_default"])
        self.assertFalse(summary["real_world_execution_allowed"])
        self.assertFalse(summary["processed_assets_modified"])

    def test_menu_source_contains_capability_map_option(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn("3.4 View capability map", text)

    def test_menu_option_2_1_uses_offline_knowledge_dry_run(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn('if choice == "2.1"', text)
        self.assertIn("app.offline_knowledge_dry_run()", text)

    def test_menu_option_2_2_uses_data_browser_summary(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn('if choice == "2.2"', text)
        self.assertIn("2.2 Data asset summary", text)
        self.assertIn("app.data_browser_summary()", text)

    def test_menu_options_3_2_and_3_3_use_evaluation_preview(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn('if choice in {"3.2", "3.3"}', text)
        self.assertIn("3.2 Scenario matrix preview", text)
        self.assertIn("3.3 Ablation experiment preview", text)
        self.assertIn("app.evaluation_preview()", text)

    def test_menu_source_contains_full_system_walkthrough_option(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn("0. Full System Walkthrough", text)
        self.assertIn("app.full_system_walkthrough", text)
        self.assertIn("--full-system-walkthrough", text)

    def test_admin_script_imports_versioned_evaluation_summary_adapter(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn("build_versioned_evaluation_summary", text)
        self.assertIn("versioned_evaluation_summary", text)

    def test_admin_script_imports_full_system_walkthrough_adapter(self):
        text = ADMIN_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertIn("build_full_system_walkthrough_summary", text)
        self.assertIn("full_system_walkthrough", text)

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
