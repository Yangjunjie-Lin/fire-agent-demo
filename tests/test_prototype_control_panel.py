from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
CONTROL_PANEL_PATH = REPO_ROOT / "scripts" / "demo" / "39_demo_prototype_control_panel.py"


def load_control_panel_module():
    spec = importlib.util.spec_from_file_location("demo_prototype_control_panel", CONTROL_PANEL_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestPrototypeControlPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not CONTROL_PANEL_PATH.exists():
            raise unittest.SkipTest("Control panel script is not present yet.")
        cls.module = load_control_panel_module()

    def test_registry_can_be_built(self):
        registry = self.module.build_demo_registry()
        self.assertIsInstance(registry, dict)
        self.assertGreater(len(registry), 0)

    def test_each_demo_entry_has_required_fields(self):
        registry = self.module.build_demo_registry()
        for demo_id, entry in registry.items():
            with self.subTest(demo_id=demo_id):
                self.assertTrue(entry.demo_id)
                self.assertTrue(entry.category_id)
                self.assertTrue(entry.category)
                self.assertTrue(entry.title)
                self.assertIsInstance(entry.description, str)
                self.assertIsInstance(entry.command, list)
                self.assertIsInstance(entry.default_args, list)
                self.assertIsInstance(entry.safe_by_default, bool)
                self.assertIsInstance(entry.writes_processed_assets, bool)
                self.assertIsInstance(entry.requires_llm, bool)
                self.assertIsInstance(entry.enabled, bool)

    def test_demo_ids_are_unique(self):
        registry = self.module.build_demo_registry()
        ids = [entry.demo_id for entry in registry.values()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_default_entries_are_safe_or_disabled(self):
        registry = self.module.build_demo_registry()
        for entry in registry.values():
            with self.subTest(demo_id=entry.demo_id):
                self.assertTrue(entry.safe_by_default or not entry.enabled)

    def test_integrated_entry_is_registered(self):
        registry = self.module.build_demo_registry()
        entry = registry["0.1"]
        command_text = " ".join(entry.command)

        self.assertEqual(entry.category_id, "0")
        self.assertIn("Integrated", entry.title)
        self.assertIn("scripts/demo/40_demo_integrated_prototype_walkthrough.py", command_text)
        self.assertTrue(entry.safe_by_default)
        self.assertFalse(entry.requires_llm)
        self.assertFalse(entry.writes_processed_assets)
        self.assertTrue(entry.enabled)

    def test_integrated_alias_resolves_to_0_1(self):
        self.assertEqual(self.module.resolve_run_target("integrated"), "0.1")
        self.assertEqual(self.module.resolve_run_target("e2e"), "0.1")
        self.assertEqual(self.module.resolve_run_target("0.1"), "0.1")

    def test_integrated_command_forwards_optional_flags(self):
        registry = self.module.build_demo_registry()
        entry = registry["0.1"]
        command = self.module.resolve_command(entry, allow_llm=True, simulate_human_approval=True)
        self.assertIn("--allow-llm", command)
        self.assertIn("--simulate-human-approval", command)

    def test_integrated_command_forwards_allow_persist_to_block(self):
        registry = self.module.build_demo_registry()
        entry = registry["0.1"]
        command = self.module.resolve_command(entry, allow_persist=True)
        self.assertIn("--allow-persist", command)

    def test_static_refresh_entries_include_no_persist(self):
        registry = self.module.build_demo_registry()
        static_entries = [entry for entry in registry.values() if entry.category_id == "2" and entry.enabled]
        self.assertGreater(len(static_entries), 0)
        for entry in static_entries:
            with self.subTest(demo_id=entry.demo_id):
                self.assertIn("--no-persist", entry.default_args)

    def test_static_review_entry_includes_no_llm(self):
        registry = self.module.build_demo_registry()
        review_entry = registry["2.2"]
        self.assertIn("--no-llm", review_entry.default_args)
        self.assertFalse(review_entry.requires_llm)

    def test_llm_entries_are_marked_requires_llm(self):
        registry = self.module.build_demo_registry()
        for demo_id in {"4.3", "4.4", "4.5"}:
            with self.subTest(demo_id=demo_id):
                self.assertTrue(registry[demo_id].requires_llm)

    def test_requires_llm_without_allow_llm_is_skipped(self):
        entry = self.module.DemoEntry(
            demo_id="T.LLM",
            category_id="4",
            category="LLM Boundary",
            title="LLM Test",
            description="Requires LLM test.",
            command=[self.module.PYTHON_TOKEN, "-c", "print('should not run')"],
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=True,
        )
        result = self.module.run_demo_entry(entry, allow_llm=False, allow_persist=False)
        self.assertEqual(result["status"], "skipped")
        self.assertIn("requires_llm=True", result["reason"])

    def test_writes_processed_without_allow_persist_is_blocked(self):
        entry = self.module.DemoEntry(
            demo_id="T.PERSIST",
            category_id="2",
            category="Static Knowledge Refresh",
            title="Persist Test",
            description="Writes processed assets test.",
            command=[self.module.PYTHON_TOKEN, "-c", "print('should not run')"],
            default_args=[],
            safe_by_default=False,
            writes_processed_assets=True,
            requires_llm=False,
        )
        result = self.module.run_demo_entry(entry, allow_llm=False, allow_persist=False)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("writes_processed_assets=True", result["reason"])

    def test_disabled_entry_is_not_executed(self):
        entry = self.module.DemoEntry(
            demo_id="T.DISABLED",
            category_id="1",
            category="Offline Knowledge Foundation",
            title="Disabled Test",
            description="Disabled entry test.",
            command=[self.module.PYTHON_TOKEN, "-c", "print('should not run')"],
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
            enabled=False,
            disabled_reason="Disabled for test.",
        )
        result = self.module.run_demo_entry(entry)
        self.assertEqual(result["status"], "disabled")
        self.assertEqual(result["reason"], "Disabled for test.")

    def test_run_full_walkthrough_stage(self):
        result = self.module.run_full_walkthrough()
        self.assertEqual(result["stage"], "prototype_demo_control_panel_v1")
        self.assertEqual(result["mode"], "full_prototype_walkthrough")
        self.assertEqual(result["recommended_top_level_entrypoint"], "python scripts/showcase_prototype.py --run full")
        self.assertEqual(result["recommended_executable_entrypoint"], "python scripts/showcase_prototype.py --run integrated")
        self.assertEqual(result["internal_control_panel_entrypoint"], "python scripts/demo/39_demo_prototype_control_panel.py --run full")

    def test_full_walkthrough_recommends_only_enabled_demos(self):
        registry = self.module.build_demo_registry()
        result = self.module.run_full_walkthrough()
        for demo_id in result["recommended_demo_ids"]:
            with self.subTest(demo_id=demo_id):
                self.assertIn(demo_id, registry)
                self.assertTrue(registry[demo_id].enabled)

    def test_full_walkthrough_recommends_integrated_demo(self):
        result = self.module.run_full_walkthrough()
        self.assertIn("0.1", result["recommended_demo_ids"])
        self.assertIn("--run integrated", result["recommended_executable_entrypoint"])

    def test_full_walkthrough_safety_boundary(self):
        result = self.module.run_full_walkthrough()
        safety_boundary = result["safety_boundary"]
        self.assertIs(safety_boundary["no_real_world_execution_authorization"], True)
        self.assertIs(safety_boundary["llm_is_optional_briefing_only"], True)
        self.assertIs(safety_boundary["static_refresh_is_dry_run_by_default"], True)
        self.assertIs(safety_boundary["processed_assets_not_modified_by_control_panel"], True)

    def test_list_demos_returns_entries(self):
        registry = self.module.build_demo_registry()
        result = self.module.list_demos(registry)
        self.assertEqual(result["stage"], "prototype_demo_control_panel_v1")
        self.assertEqual(result["mode"], "list_demos")
        self.assertEqual(result["recommended_top_level_entrypoint"], "python scripts/showcase_prototype.py --list")
        self.assertGreater(result["demo_count"], 0)
        self.assertIn("entries", result)

    def test_category_filter_returns_only_requested_category(self):
        registry = self.module.build_demo_registry()
        result = self.module.list_demos(registry, category_id="3")
        self.assertGreater(result["demo_count"], 0)
        for entry in result["entries"]:
            self.assertEqual(entry["category_id"], "3")

    def test_category_zero_returns_integrated_entry(self):
        registry = self.module.build_demo_registry()
        result = self.module.list_demos(registry, category_id="0")
        self.assertEqual(result["demo_count"], 1)
        self.assertEqual(result["entries"][0]["demo_id"], "0.1")


if __name__ == "__main__":
    unittest.main()
