from __future__ import annotations

import importlib.util
import py_compile
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
INTEGRATED_SCRIPT_PATH = (
    REPO_ROOT / "scripts" / "demo" / "40_demo_integrated_prototype_walkthrough.py"
)
PROCESSED_DATA_DIR = REPO_ROOT / "data" / "processed"

REQUIRED_STAGE_NAMES = {
    "scenario_input",
    "structured_incident",
    "rule_matching",
    "evidence_retrieval",
    "dynamic_state",
    "risk_confidence",
    "agent_brain",
    "evidence_bundle",
    "safety_checker",
    "hitl",
    "deterministic_final_response",
    "final_display",
}


def load_integrated_module():
    spec = importlib.util.spec_from_file_location(
        "demo_integrated_prototype_walkthrough",
        INTEGRATED_SCRIPT_PATH,
    )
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


class TestIntegratedPrototypeWalkthrough(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not INTEGRATED_SCRIPT_PATH.exists():
            raise unittest.SkipTest("Integrated walkthrough script is not present yet.")
        cls.module = load_integrated_module()

    def test_integrated_script_exists(self):
        self.assertTrue(INTEGRATED_SCRIPT_PATH.is_file())

    def test_integrated_script_compiles(self):
        py_compile.compile(str(INTEGRATED_SCRIPT_PATH), doraise=True)

    def test_default_run_returns_safe_dict(self):
        result = self.module.run_integrated_walkthrough()

        self.assertIsInstance(result, dict)
        self.assertEqual(result["stage"], "integrated_prototype_walkthrough_v1")
        self.assertIs(result["research_demo_only"], True)
        self.assertIs(result["real_world_execution_allowed"], False)
        self.assertIs(result["safe_by_default"], True)
        self.assertIs(result["llm_used"], False)

    def test_required_stage_names_are_reported(self):
        result = self.module.run_integrated_walkthrough()
        stage_names = {item["stage"] for item in result["stage_statuses"]}

        self.assertTrue(REQUIRED_STAGE_NAMES.issubset(stage_names))

    def test_default_run_does_not_write_processed_assets(self):
        before = processed_snapshot()
        self.module.run_integrated_walkthrough()
        after = processed_snapshot()

        self.assertEqual(before, after)

    def test_llm_stage_is_skipped_by_default(self):
        result = self.module.run_integrated_walkthrough()
        status_by_stage = {
            item["stage"]: item["status"]
            for item in result["stage_statuses"]
        }

        self.assertEqual(status_by_stage["llm_briefing"], "skipped")
        self.assertEqual(status_by_stage["output_safety"], "skipped")
        self.assertIs(result["llm_used"], False)

    def test_fallback_to_deterministic_response_when_llm_skipped(self):
        full = self.module.run_integrated_walkthrough(full_json=True)
        final_display = full["final_display"]

        self.assertEqual(final_display["source"], "deterministic_final_response")
        self.assertIs(final_display["fallback_used"], True)
        self.assertIn("display_text", final_display)

    def test_full_json_shape_can_be_generated(self):
        full = self.module.run_integrated_walkthrough(full_json=True)

        self.assertEqual(full["stage"], "integrated_prototype_walkthrough_v1")
        self.assertIn("scenario_input", full)
        self.assertIn("structured_incident", full)
        self.assertIn("risk_assessment", full)
        self.assertIn("agent_output", full)
        self.assertIn("evidence_bundles", full)
        self.assertIn("citation_audit", full)
        self.assertIn("run_summary", full)

    def test_no_subprocess_chaining_in_integrated_script(self):
        text = INTEGRATED_SCRIPT_PATH.read_text(encoding="utf-8")

        self.assertNotIn("import subprocess", text)
        self.assertNotIn("subprocess.run", text)
        self.assertIn("run_behavior_demo", text)
        self.assertIn("run_agent_brain_with_mode", text)
        self.assertIn("build_evidence_bundles", text)

    def test_allow_llm_flag_is_explicit(self):
        full = self.module.run_integrated_walkthrough(
            allow_llm=False,
            full_json=True,
        )

        self.assertEqual(full["llm_briefing"]["status"], "skipped")
        self.assertIn("--allow-llm", full["llm_briefing"]["reason"])


if __name__ == "__main__":
    unittest.main()
