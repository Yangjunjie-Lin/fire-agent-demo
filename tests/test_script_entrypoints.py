from __future__ import annotations

import py_compile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
ADMIN_DIR = SCRIPTS_DIR / "admin"
MODULES_DIR = SCRIPTS_DIR / "modules"
INTEGRATION_DIR = SCRIPTS_DIR / "integration"
EVALUATION_DIR = SCRIPTS_DIR / "evaluation"

ALLOWED_MAINLINE_DIRS = {"admin", "modules", "integration", "evaluation", "__pycache__"}

MODULE_SCRIPTS = [
    MODULES_DIR / "01_run_offline_knowledge_foundation.py",
    MODULES_DIR / "02_run_static_knowledge_refresh.py",
    MODULES_DIR / "03_run_kg_graphrag_evidence.py",
    MODULES_DIR / "04_run_dynamic_state.py",
    MODULES_DIR / "05_run_rule_evidence_state_fusion.py",
    MODULES_DIR / "06_run_safety_hitl_llm_boundary.py",
    MODULES_DIR / "07_run_llm_briefing.py",
]

INTEGRATION_SCRIPTS = [
    INTEGRATION_DIR / "01_run_layer1_module_validation.py",
    INTEGRATION_DIR / "02_run_layer2_cross_module_integration.py",
    INTEGRATION_DIR / "03_run_layer3_full_pipeline.py",
]

EVALUATION_SCRIPTS = [
    EVALUATION_DIR / "01_run_scenario_matrix.py",
    EVALUATION_DIR / "02_run_ablation.py",
    EVALUATION_DIR / "03_export_evaluation_report.py",
]

REMOVED_MAINLINE_DIRS = [
    SCRIPTS_DIR / "smoke",
    SCRIPTS_DIR / "full_system",
    SCRIPTS_DIR / "legacy",
    SCRIPTS_DIR / "demo",
    SCRIPTS_DIR / "pipeline",
]

REMOVED_ROOT_ENTRYPOINTS = [
    SCRIPTS_DIR / "showcase_prototype.py",
    SCRIPTS_DIR / "run_data_pipeline.py",
]


class TestScriptEntrypoints(unittest.TestCase):
    def test_run_oriented_directories_exist(self):
        self.assertTrue((SCRIPTS_DIR / "README.md").is_file())
        self.assertTrue((SCRIPTS_DIR / "_run_common.py").is_file())
        self.assertTrue(ADMIN_DIR.is_dir())
        self.assertTrue(MODULES_DIR.is_dir())
        self.assertTrue(INTEGRATION_DIR.is_dir())
        self.assertTrue(EVALUATION_DIR.is_dir())

    def test_removed_mainline_directories_do_not_exist(self):
        for path in REMOVED_MAINLINE_DIRS:
            with self.subTest(path=path):
                self.assertFalse(path.exists())

    def test_removed_root_entrypoints_do_not_exist(self):
        for path in REMOVED_ROOT_ENTRYPOINTS:
            with self.subTest(path=path):
                self.assertFalse(path.exists())

    def test_no_root_level_numbered_compatibility_scripts(self):
        numbered_scripts = sorted(SCRIPTS_DIR.glob("[0-9][0-9]_*.py"))
        self.assertEqual([], numbered_scripts)

    def test_module_scripts_exist_and_compile(self):
        for path in MODULE_SCRIPTS:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
                py_compile.compile(str(path), doraise=True)

    def test_integration_scripts_exist_and_compile(self):
        for path in INTEGRATION_SCRIPTS:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
                py_compile.compile(str(path), doraise=True)

    def test_evaluation_scripts_exist_and_compile(self):
        for path in EVALUATION_SCRIPTS:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
                py_compile.compile(str(path), doraise=True)

    def test_admin_entrypoint_exists_and_compiles(self):
        path = ADMIN_DIR / "01_admin_control_panel_v2.py"
        self.assertTrue(path.is_file())
        py_compile.compile(str(path), doraise=True)

    def test_scripts_readme_is_run_oriented(self):
        text = (SCRIPTS_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("scripts/modules/", text)
        self.assertIn("scripts/integration/", text)
        self.assertIn("scripts/evaluation/", text)
        self.assertIn("01_run_layer1_module_validation.py", text)
        self.assertIn("02_run_layer2_cross_module_integration.py", text)
        self.assertIn("03_run_layer3_full_pipeline.py", text)
        self.assertIn("02_run_ablation.py", text)
        self.assertNotIn("scripts/smoke/", text)
        self.assertNotIn("scripts/full_system/", text)
        self.assertNotIn("scripts/legacy/", text)
        self.assertNotIn("showcase_prototype.py", text)

    def test_no_unexpected_mainline_script_directories(self):
        actual_dirs = {path.name for path in SCRIPTS_DIR.iterdir() if path.is_dir()}
        self.assertTrue(actual_dirs.issubset(ALLOWED_MAINLINE_DIRS))


if __name__ == "__main__":
    unittest.main()
