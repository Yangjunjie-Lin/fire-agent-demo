from __future__ import annotations

import sys
from pathlib import Path
import unittest

from fire_agent_demo.shared.paths import REPO_ROOT

SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"

for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def load_core_pipeline():
    from fire_agent_demo.control_planes.scenario_runner import result_views as module
    from fire_agent_demo.runtime.pipeline import orchestrator as _orch

    module.run_full_pipeline = _orch.run_full_pipeline
    module.DEFAULT_SCENARIO = _orch.DEFAULT_SCENARIO
    module.TIMED_MODULE_KEYS = getattr(_orch, "TIMED_MODULE_KEYS", ())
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
        plan = self.run_result.get("routing_plan")
        self.assertIsInstance(plan, dict)
        self.assertEqual("safe_router_v2", plan.get("stage"))
        self.assertEqual("Safety-Aware Fire Emergency Router", plan.get("module_name"))
        self.assertEqual("SAFE-Router", plan.get("module_short_name"))
        self.assertEqual(4, len(plan.get("stages", [])))
        self.assertGreaterEqual(len(plan.get("innovation_claims", [])), 4)
        self.assertEqual(3, len(plan.get("selected_tools", [])))
        self.assertGreaterEqual(len(plan.get("routing_decisions", [])), 6)
        self.assertIn("dependency_check", plan)
        self.assertIn("degraded_mode", plan)

    def test_safe_router_module_result_contract(self):
        result = self.pipeline.build_safe_router_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "safe_router")
        output = result.get("output_summary", {})

        self.assertEqual("completed", result.get("status"))
        self.assertTrue(result.get("ready_for_integration"))
        self.assertEqual("safe_router_v2", output.get("stage"))
        self.assertEqual("passed", output.get("dependency_status"))
        self.assertGreater(output.get("selected_tool_count"), 0)
        self.assertGreater(output.get("required_tool_count"), 0)
        self.assertFalse(output.get("real_world_execution_allowed"))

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
        from fire_agent_demo.control_planes.resource_refresh import (
            build_offline_knowledge_foundation_result,
        )

        result = build_offline_knowledge_foundation_result()
        self.check_module_result(result, "offline_knowledge_foundation")
        self.assertIn("source_category_count", result["output_summary"])

    def test_static_knowledge_refresh_contract(self):
        from fire_agent_demo.control_planes.resource_refresh import (
            build_static_knowledge_refresh_result,
        )

        result = build_static_knowledge_refresh_result()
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
        self.assertIn("uncertainty_fields_available", result["output_summary"])

    def test_rule_evidence_state_fusion_contract(self):
        result = self.pipeline.build_rule_evidence_state_fusion_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "rule_evidence_state_fusion")
        self.assertIn("matched_rule_count", result["output_summary"])
        self.assertIn("evidence_result_count", result["output_summary"])
        self.assertIn("safe_router_stage_count", result["output_summary"])

    def test_safety_hitl_boundary_contract(self):
        result = self.pipeline.build_safety_hitl_llm_boundary_result(self.scenario, pipeline=self.run_result)
        self.check_module_result(result, "safety_hitl_llm_boundary")
        self.assertIn("blocked_action_count", result["output_summary"])
        self.assertFalse(result["output_summary"].get("llm_can_make_final_decision"))

    def test_deterministic_composer_contract(self):
        result = self.pipeline.build_deterministic_composer_result(
            self.scenario, pipeline=self.run_result
        )
        self.check_module_result(result, "deterministic_composer")
        self.assertEqual(
            "deterministic_natural_language_composition_v2",
            result["output_summary"].get("composition_stage"),
        )
        self.assertFalse(result["output_summary"].get("real_world_execution_allowed"))


if __name__ == "__main__":
    unittest.main()
