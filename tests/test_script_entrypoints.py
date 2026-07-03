from __future__ import annotations

import importlib.util
import py_compile
import re
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
DEMO_DIR = SCRIPTS_DIR / "demo"
PIPELINE_DIR = SCRIPTS_DIR / "pipeline"
ADMIN_DIR = SCRIPTS_DIR / "admin"
SMOKE_DIR = SCRIPTS_DIR / "smoke"
INTEGRATION_DIR = SCRIPTS_DIR / "integration"
FULL_SYSTEM_DIR = SCRIPTS_DIR / "full_system"
LEGACY_DIR = SCRIPTS_DIR / "legacy"
SHOWCASE_PROTOTYPE_PATH = SCRIPTS_DIR / "showcase_prototype.py"
CONTROL_PANEL_PATH = DEMO_DIR / "39_demo_prototype_control_panel.py"
INTEGRATED_WALKTHROUGH_PATH = DEMO_DIR / "40_demo_integrated_prototype_walkthrough.py"
ADMIN_CONTROL_PANEL_V2_PATH = ADMIN_DIR / "01_admin_control_panel_v2.py"

RECOMMENDED_DEMO_FILES = [
    DEMO_DIR / "32_demo_risk_assessment.py",
    DEMO_DIR / "33_demo_threshold_event_simulation.py",
    DEMO_DIR / "34_demo_scenario_matrix.py",
    DEMO_DIR / "35_demo_dynamic_reg_showcase.py",
    DEMO_DIR / "36_demo_evaluation_ablation.py",
    DEMO_DIR / "37_demo_compact_evaluation_report.py",
    DEMO_DIR / "38_demo_graphrag_evidence_trace.py",
    DEMO_DIR / "39_demo_prototype_control_panel.py",
    DEMO_DIR / "40_demo_integrated_prototype_walkthrough.py",
]

RECOMMENDED_PIPELINE_FILES = [
    PIPELINE_DIR / "08_static_update_sampling.py",
    PIPELINE_DIR / "09_static_update_review_queue.py",
    PIPELINE_DIR / "10_static_update_ingestion_plan.py",
]

RECOMMENDED_ADMIN_FILES = [
    ADMIN_CONTROL_PANEL_V2_PATH,
]

ROOT_COMPATIBILITY_WRAPPERS = [
    SCRIPTS_DIR / "00_ocr_scanned_pdfs.py",
    SCRIPTS_DIR / "01_extract_text.py",
    SCRIPTS_DIR / "02_clean_chunks.py",
    SCRIPTS_DIR / "03_build_database.py",
    SCRIPTS_DIR / "04_build_candidate_kg.py",
    SCRIPTS_DIR / "05_export_clean_text.py",
    SCRIPTS_DIR / "06_validate_clean_corpus.py",
    SCRIPTS_DIR / "07_build_processed_data.py",
    SCRIPTS_DIR / "10_demo_behavior.py",
    SCRIPTS_DIR / "11_demo_rule_matcher.py",
    SCRIPTS_DIR / "12_demo_evidence_retriever.py",
    SCRIPTS_DIR / "13_demo_tool_runner.py",
    SCRIPTS_DIR / "14_demo_agent_brain.py",
    SCRIPTS_DIR / "15_demo_response_composer.py",
    SCRIPTS_DIR / "16_demo_safety_checker.py",
    SCRIPTS_DIR / "17_demo_human_in_the_loop.py",
    SCRIPTS_DIR / "18_demo_final_response.py",
    SCRIPTS_DIR / "20_demo_crypto_auth.py",
    SCRIPTS_DIR / "21_demo_crypto_auth_v1_1.py",
    SCRIPTS_DIR / "22_demo_audit_log.py",
    SCRIPTS_DIR / "23_demo_secure_full_pipeline.py",
    SCRIPTS_DIR / "24_demo_key_manager.py",
    SCRIPTS_DIR / "25_demo_llm_briefing.py",
    SCRIPTS_DIR / "26_demo_llm_agent_brain.py",
    SCRIPTS_DIR / "27_demo_secure_pipeline_llm_agent_brain.py",
    SCRIPTS_DIR / "28_demo_llm_output_safety.py",
    SCRIPTS_DIR / "29_demo_dynamic_state_db.py",
    SCRIPTS_DIR / "30_demo_db_backed_dynamic_tools.py",
    SCRIPTS_DIR / "31_demo_occupancy_dynamic_tool.py",
    SCRIPTS_DIR / "32_demo_risk_assessment.py",
    SCRIPTS_DIR / "33_demo_threshold_event_simulation.py",
    SCRIPTS_DIR / "34_demo_scenario_matrix.py",
    SCRIPTS_DIR / "35_demo_dynamic_reg_showcase.py",
    SCRIPTS_DIR / "36_demo_evaluation_ablation.py",
    SCRIPTS_DIR / "37_demo_compact_evaluation_report.py",
    SCRIPTS_DIR / "run_data_pipeline.py",
]

OLD_ROOT_ENTRYPOINT_PATTERN = re.compile(
    r"python\s+scripts/"
    r"(?!(?:demo/|pipeline/|admin/|showcase_secure_pipeline\.py|showcase_prototype\.py))"
    r"(?:\d{2}_[A-Za-z0-9_]+\.py|run_data_pipeline\.py)"
)


def load_control_panel_module():
    spec = importlib.util.spec_from_file_location(
        "demo_prototype_control_panel_for_entrypoint_tests",
        CONTROL_PANEL_PATH,
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestScriptEntrypoints(unittest.TestCase):
    def test_script_directories_exist(self):
        self.assertTrue(SHOWCASE_PROTOTYPE_PATH.is_file())
        self.assertTrue(DEMO_DIR.is_dir())
        self.assertTrue(PIPELINE_DIR.is_dir())
        self.assertTrue(ADMIN_DIR.is_dir())
        self.assertTrue(SMOKE_DIR.is_dir())
        self.assertTrue(INTEGRATION_DIR.is_dir())
        self.assertTrue(FULL_SYSTEM_DIR.is_dir())
        self.assertTrue(LEGACY_DIR.is_dir())

    def test_showcase_control_panel_and_admin_entrypoints_compile(self):
        for path in (
            SHOWCASE_PROTOTYPE_PATH,
            CONTROL_PANEL_PATH,
            INTEGRATED_WALKTHROUGH_PATH,
            ADMIN_CONTROL_PANEL_V2_PATH,
        ):
            with self.subTest(path=path):
                py_compile.compile(str(path), doraise=True)

    def test_recommended_demo_files_exist(self):
        for path in RECOMMENDED_DEMO_FILES:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())

    def test_integrated_walkthrough_entrypoint_exists(self):
        self.assertTrue(INTEGRATED_WALKTHROUGH_PATH.is_file())

    def test_admin_control_panel_v2_entrypoint_exists(self):
        self.assertTrue(ADMIN_CONTROL_PANEL_V2_PATH.is_file())

    def test_recommended_pipeline_files_exist(self):
        for path in RECOMMENDED_PIPELINE_FILES:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())

    def test_recommended_admin_files_exist(self):
        for path in RECOMMENDED_ADMIN_FILES:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())

    def test_readmes_and_docs_do_not_recommend_root_level_legacy_paths(self):
        docs = [REPO_ROOT / "README.md", REPO_ROOT / "README.zh-CN.md"]
        docs.extend((REPO_ROOT / "docs").rglob("*.md"))
        for path in docs:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIsNone(OLD_ROOT_ENTRYPOINT_PATTERN.search(text))

    def test_readmes_and_docs_mention_admin_full_system_walkthrough(self):
        docs = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "README.zh-CN.md",
            REPO_ROOT / "docs" / "README.md",
            REPO_ROOT / "docs" / "zh-CN" / "04-Demo运行与测试指南.md",
        ]
        for path in docs:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn("--full-system-walkthrough", text)

    def test_readmes_and_docs_mention_admin_control_panel_v2(self):
        docs = [
            REPO_ROOT / "README.md",
            REPO_ROOT / "README.zh-CN.md",
            REPO_ROOT / "docs" / "README.md",
            REPO_ROOT / "docs" / "zh-CN" / "04-Demo运行与测试指南.md",
        ]
        for path in docs:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn("scripts/admin/01_admin_control_panel_v2.py", text)

    def test_scripts_readme_documents_entrypoint_rules(self):
        text = (SCRIPTS_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("scripts/admin/01_admin_control_panel_v2.py", text)
        self.assertIn("scripts/smoke/", text)
        self.assertIn("scripts/integration/", text)
        self.assertIn("scripts/full_system/", text)
        self.assertIn("scripts/legacy/", text)
        self.assertIn("scripts/demo/", text)
        self.assertIn("scripts/pipeline/", text)
        self.assertIn("deprecated compatibility wrappers", text)

    def test_showcase_prototype_is_thin_launcher(self):
        text = SHOWCASE_PROTOTYPE_PATH.read_text(encoding="utf-8")
        self.assertIn("runpy.run_path", text)
        self.assertIn("39_demo_prototype_control_panel.py", text)
        self.assertNotIn("build_demo_registry", text)
        self.assertNotIn("DemoEntry", text)

    def test_root_compatibility_wrappers_are_thin_and_compile(self):
        for path in ROOT_COMPATIBILITY_WRAPPERS:
            with self.subTest(path=path):
                text = path.read_text(encoding="utf-8")
                self.assertIn("# Deprecated compatibility wrapper.", text)
                self.assertIn("from _compat import run_script", text)
                py_compile.compile(str(path), doraise=True)

    def test_control_panel_commands_use_grouped_entrypoints(self):
        module = load_control_panel_module()
        registry = module.build_demo_registry()
        for entry in registry.values():
            with self.subTest(demo_id=entry.demo_id):
                if not entry.command:
                    continue
                command_text = " ".join(entry.command)
                self.assertNotRegex(command_text, OLD_ROOT_ENTRYPOINT_PATTERN)
                script_paths = [
                    part
                    for part in entry.command
                    if part.startswith("scripts/") and part.endswith(".py")
                ]
                for script_path in script_paths:
                    self.assertTrue(script_path.startswith("scripts/demo/") or script_path.startswith("scripts/pipeline/"))


if __name__ == "__main__":
    unittest.main()
