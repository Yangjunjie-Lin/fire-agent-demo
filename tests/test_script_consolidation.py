from __future__ import annotations

import py_compile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
SMOKE_DIR = SCRIPTS_DIR / "smoke"
INTEGRATION_DIR = SCRIPTS_DIR / "integration"
FULL_SYSTEM_DIR = SCRIPTS_DIR / "full_system"
LEGACY_DIR = SCRIPTS_DIR / "legacy"

SMOKE_SCRIPTS = [
    SMOKE_DIR / "01_smoke_capability_map.py",
    SMOKE_DIR / "02_smoke_online_incident_flow.py",
    SMOKE_DIR / "03_smoke_data_browser_readonly.py",
    SMOKE_DIR / "04_smoke_offline_knowledge_dryrun.py",
    SMOKE_DIR / "05_smoke_evaluation_preview.py",
    SMOKE_DIR / "06_smoke_versioned_evaluation_summary.py",
    SMOKE_DIR / "07_smoke_full_system_walkthrough.py",
]

INTEGRATION_SCRIPTS = [
    INTEGRATION_DIR / "01_online_to_data_browser.py",
    INTEGRATION_DIR / "02_online_to_evaluation.py",
    INTEGRATION_DIR / "03_offline_to_data_browser.py",
    INTEGRATION_DIR / "04_offline_to_evaluation.py",
    INTEGRATION_DIR / "05_evaluation_to_versioned_summary.py",
]

FULL_SYSTEM_SCRIPTS = [
    FULL_SYSTEM_DIR / "01_full_system_walkthrough.py",
]

UNSAFE_SCRIPT_PATTERNS = [
    "subprocess",
    "Popen",
    "uvicorn",
    "FastAPI",
    "GraphDatabase",
    "chromadb",
    "scrapy crawl",
    "allow_llm=True",
    "allow_persist=True",
    "real_world_execution_allowed=True",
]


class TestScriptConsolidation(unittest.TestCase):
    def test_consolidated_script_directories_exist(self):
        for path in (SMOKE_DIR, INTEGRATION_DIR, FULL_SYSTEM_DIR, LEGACY_DIR):
            with self.subTest(path=path):
                self.assertTrue(path.is_dir())
                self.assertTrue((path / "README.md").is_file())

    def test_new_scripts_exist_and_compile(self):
        for path in [*SMOKE_SCRIPTS, *INTEGRATION_SCRIPTS, *FULL_SYSTEM_SCRIPTS]:
            with self.subTest(path=path):
                self.assertTrue(path.is_file())
                py_compile.compile(str(path), doraise=True)

    def test_script_helper_compiles(self):
        py_compile.compile(str(SCRIPTS_DIR / "_admin_smoke.py"), doraise=True)

    def test_scripts_readme_documents_three_layer_structure(self):
        text = (SCRIPTS_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("Layer 1", text)
        self.assertIn("Layer 2", text)
        self.assertIn("Layer 3", text)
        self.assertIn("scripts/smoke/", text)
        self.assertIn("scripts/integration/", text)
        self.assertIn("scripts/full_system/", text)
        self.assertIn("scripts/legacy/", text)
        self.assertIn("--full-system-walkthrough", text)

    def test_smoke_scripts_avoid_unsafe_execution_patterns(self):
        for path in SMOKE_SCRIPTS:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path):
                for pattern in UNSAFE_SCRIPT_PATTERNS:
                    self.assertNotIn(pattern, text)

    def test_integration_scripts_avoid_unsafe_execution_patterns(self):
        for path in INTEGRATION_SCRIPTS:
            text = path.read_text(encoding="utf-8")
            with self.subTest(path=path):
                for pattern in UNSAFE_SCRIPT_PATTERNS:
                    self.assertNotIn(pattern, text)

    def test_full_system_script_uses_admin_facade_helper(self):
        text = (FULL_SYSTEM_DIR / "01_full_system_walkthrough.py").read_text(encoding="utf-8")
        self.assertIn("create_demo_app", text)
        self.assertIn("full_system_walkthrough", text)
        self.assertIn("save_incident_record=False", text)

    def test_legacy_readme_documents_preserved_paths(self):
        text = (LEGACY_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("Root numbered wrappers", text)
        self.assertIn("scripts/demo/40_demo_integrated_prototype_walkthrough.py", text)
        self.assertIn("scripts/admin/01_admin_control_panel_v2.py --full-system-walkthrough", text)


if __name__ == "__main__":
    unittest.main()
