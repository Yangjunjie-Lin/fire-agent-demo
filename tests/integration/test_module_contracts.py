from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"

for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def load_core_pipeline():
    spec = importlib.util.spec_from_file_location("test_core_pipeline", SCRIPTS_DIR / "_core_pipeline.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class TestModuleContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline = load_core_pipeline()
        cls.scenario = cls.pipeline.DEFAULT_SCENARIO
        cls.run_result = cls.pipeline.run_full_pipeline(cls.scenario)

    def check_module_result(self, result: dict, module_id: str):
        self.assertEqual("module_run_result_v1", result.get("stage"))
        self.assertEqual(module_id, result.get("module_id"))
        self.assertIsInstance(result.get("input_summary"), dict)
        self.assertIsInstance(result.get("output_summary"), dict)
        self.assertIn("ready_for_integration", result)
        self.assertFalse(result.get("processed_assets_modified"))

    def test_full_pipeline_contains_safe_router_plan(self):
        supervisor = self.run_result.get("supervisor_plan")
        self.assertIsInstance(supervisor, dict)
        self.assertEqual("safe_router_v1", supervisor.get("stage"))
        self.assertEqual("Safety-Aware Fire Emergency Router", supervisor.get("module_name"))
        self.assertEqual("SAFE-Router", supervisor.get("module_short_name"))
        self.assertEqual(3, len(supervisor.get("ai_stages", [])))
        self.assertGreaterEqual(len(supervisor.get("innovation_claims", [])), 4)
        self.assertGreaterEqual(len(supervisor.get("selected_tools", [])), 6)
        self.assertGreaterEqual(len(supervisor.get("routing_decisions", [])), 7)
        self.assertIn("dependency_check", supervisor)
        self.assertIn("degraded_mode", supervisor)

    def test_safe_router_module_result_contract(self):
        result = self.pipeline.build_safe_router_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "safe_router")
        output = result.get("output_summary", {})

        self.assertEqual("completed", result.get("status"))
        self.assertTrue(result.get("ready_for_integration"))
        self.assertEqual("safe_router_v1", output.get("stage"))
        self.assertEqual("SAFE-Router", output.get("module_short_name"))
        self.assertEqual("passed", output.get("dependency_status"))
        self.assertGreater(output.get("selected_tool_count"), 0)
        self.assertGreater(output.get("routing_decision_count"), 0)
        self.assertFalse(output.get("safe_router_final_decision_making"))

    def test_active_scripts_do_not_import_legacy_run_common(self):
        active_script_roots = [
            SCRIPTS_DIR / "modules",
            SCRIPTS_DIR / "integration",
            SCRIPTS_DIR / "evaluation",
        ]
        offenders: list[str] = []

        for script_root in active_script_roots:
            for path in sorted(script_root.glob("*.py")):
                text = path.read_text(encoding="utf-8")
                if "_run_common" in text:
                    offenders.append(path.relative_to(REPO_ROOT).as_posix())

        self.assertEqual([], offenders)

    def test_offline_knowledge_foundation_contract(self):
        result = self.pipeline.build_offline_knowledge_foundation_result()
        self.check_module_result(result, "offline_knowledge_foundation")
        self.assertIn("source_category_count", result["output_summary"])

    def test_static_knowledge_refresh_contract(self):
        result = self.pipeline.build_static_knowledge_refresh_result()
        self.check_module_result(result, "static_knowledge_refresh")
        self.assertIn("mode", result["output_summary"])

    def test_kg_graphrag_evidence_contract(self):
        result = self.pipeline.build_kg_graphrag_evidence_result()
        self.check_module_result(result, "kg_graphrag_evidence")
        self.assertIn("evidence_chunk_count", result["output_summary"])

    def test_dynamic_state_contract(self):
        result = self.pipeline.build_dynamic_state_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "dynamic_state")
        self.assertIn("dynamic_state_present", result["output_summary"])
        self.assertIn("supervisor_tool_count", result["output_summary"])

    def test_rule_evidence_state_fusion_contract(self):
        result = self.pipeline.build_rule_evidence_state_fusion_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "rule_evidence_state_fusion")
        self.assertIn("matched_rule_count", result["output_summary"])
        self.assertIn("evidence_result_count", result["output_summary"])
        self.assertIn("supervisor_stage_count", result["output_summary"])

    def test_safety_hitl_boundary_contract(self):
        result = self.pipeline.build_safety_hitl_llm_boundary_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "safety_hitl_llm_boundary")
        self.assertIn("blocked_action_count", result["output_summary"])
        self.assertFalse(result["output_summary"].get("llm_can_make_final_decision"))

    def test_llm_briefing_contract(self):
        result = self.pipeline.build_llm_briefing_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "llm_briefing")
        self.assertTrue(result["output_summary"].get("llm_enabled"))
        self.assertEqual("llm_primary_agent_brain", result["output_summary"].get("supervisor_next_stage"))


if __name__ == "__main__":
    unittest.main()
