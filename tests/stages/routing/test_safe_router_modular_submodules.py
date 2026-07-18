from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.runtime.stages.routing.requirements import detect_evidence_requirements
from fire_agent_demo.runtime.stages.input import canonicalize_input
from fire_agent_demo.runtime.stages.routing.module_routing import build_module_routing
from fire_agent_demo.runtime.stages.routing.risk_tagging import tag_risks
from fire_agent_demo.runtime.stages.routing.classification import classify_scenario


class TestSafeRouterModularSubmodules(unittest.TestCase):
    def test_five_submodules_can_run_independently(self):
        scenario = "商场三楼有浓烟，疑似有人被困，能不能直接进去查看？"
        behavior = {
            "structured_incident": {"query": scenario, "incident_type": "fire", "location": "商场三楼", "smoke_state": "present"},
            "routing_decision": {"routes": ["4A_cag_rules", "4B_kg_graphrag"]},
            "routes": ["4A_cag_rules", "4B_kg_graphrag"],
            "tool_queries": [],
            "evidence_results": {"matches": [{"source_id": "unit"}]},
            "tool_results": {"unit": True},
        }

        normalized = canonicalize_input(scenario)
        classification = classify_scenario(scenario, normalized)
        risk = tag_risks(scenario, normalized, classification)
        evidence = detect_evidence_requirements(scenario, risk, normalized)
        routing = build_module_routing(evidence["features"], behavior)

        self.assertEqual("deterministic_input_canonicalization_v1", normalized["stage"])
        self.assertEqual("safe_router_scenario_classification_v1", classification["stage"])
        self.assertEqual("safe_router_risk_tagging_v2", risk["stage"])
        self.assertEqual("safe_router_evidence_requirement_detection_v3_low_confidence_escalation", evidence["stage"])
        self.assertEqual("safe_router_module_routing_v1", routing["stage"])
        self.assertIn("no_unsupported_fact_completion", normalized["normalization_trace"])
        self.assertIn(classification["primary_type"], {"suspected_building_fire", "trapped_person_rescue_context"})
        self.assertTrue(risk["features"]["smoke_detected"])
        self.assertTrue(evidence["features"]["evidence_needed"])
        self.assertEqual("passed", routing["dependency_check"]["status"])


if __name__ == "__main__":
    unittest.main()
