from __future__ import annotations

import sys
from pathlib import Path
import unittest

from tests._optional_dependency_stubs import (
    disable_llm_api_env,
    install_optional_llm_dependency_stubs,
    restore_env,
)
from fire_agent_demo.shared.paths import REPO_ROOT


SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"

for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def load_core_pipeline():
    install_optional_llm_dependency_stubs()
    from fire_agent_demo.control_planes.scenario_runner import result_views as module
    from fire_agent_demo.runtime.pipeline import orchestrator as _orch

    module.run_full_pipeline = _orch.run_full_pipeline
    module.DEFAULT_SCENARIO = _orch.DEFAULT_SCENARIO
    module.TIMED_MODULE_KEYS = getattr(_orch, "TIMED_MODULE_KEYS", ())
    return module


class TestIntegrationLayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old_llm_keys = disable_llm_api_env()
        cls.pipeline = load_core_pipeline()
        cls.scenario = cls.pipeline.DEFAULT_SCENARIO
        cls.full_result = cls.pipeline.run_full_pipeline(cls.scenario)

    @classmethod
    def tearDownClass(cls):
        restore_env(cls._old_llm_keys)

    def test_layer1_module_set_is_ready_for_layer2(self):
        modules = [
            cls_result
            for cls_result in [
                self.pipeline.build_dynamic_state_result(self.scenario, pipeline=self.full_result),
                self.pipeline.build_rule_evidence_state_fusion_result(self.scenario, pipeline=self.full_result),
                self.pipeline.build_safety_hitl_llm_boundary_result(self.scenario, pipeline=self.full_result),
                self.pipeline.build_deterministic_composer_result(
                    self.scenario, pipeline=self.full_result
                ),
            ]
        ]
        self.assertTrue(all(item.get("ready_for_integration") for item in modules))

    def test_layer2_edges_have_required_outputs(self):
        dynamic = self.pipeline.build_dynamic_state_result(self.scenario, pipeline=self.full_result)
        fusion = self.pipeline.build_rule_evidence_state_fusion_result(self.scenario, pipeline=self.full_result)
        boundary = self.pipeline.build_safety_hitl_llm_boundary_result(self.scenario, pipeline=self.full_result)
        self.assertIn("dynamic_state_present", dynamic["output_summary"])
        self.assertIn("evidence_result_count", fusion["output_summary"])
        self.assertIn("blocked_action_count", boundary["output_summary"])

    def test_layer3_record_contract(self):
        record = self.pipeline.build_layer3_record(self.scenario)
        self.assertEqual("manual_scenario", record.get("scenario_id"))
        self.assertIn("risk_level", record)
        self.assertIn("matched_rule_count", record)
        self.assertIn("evidence_count", record)
        self.assertIn("blocked_action_count", record)
        self.assertIn("evaluation_record", record)
        self.assertFalse(record["evaluation_record"].get("processed_assets_modified"))


if __name__ == "__main__":
    unittest.main()
