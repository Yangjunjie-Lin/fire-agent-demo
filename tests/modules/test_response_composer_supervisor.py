from __future__ import annotations

import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent.final_response_composer import compose_final_response
from fire_agent_demo.agent.response_composer import compose_response


def minimal_agent_brain() -> dict:
    return {
        "situation_summary": {
            "risk_level": "high",
            "scenario_type": "fire",
            "building_name": "demo building",
            "floor": "3F",
            "area_type": "electrical room",
            "building_type": "commercial",
            "fire_type": "electrical",
            "smoke_level": "high",
            "possible_trapped_people": True,
            "has_blocked_route": False,
            "human_confirmation_required": True,
        },
        "critical_findings": [],
        "candidate_actions": [],
        "blocked_actions": [],
        "missing_confirmations": [],
        "evidence_used": {"top_rules": [], "top_evidence": []},
        "dynamic_state_used": {"routes": {}, "stale_data_warnings": []},
        "requires_human_confirmation": True,
    }


def supervisor_plan() -> dict:
    return {
        "stage": "supervisor_agent_v2",
        "mode": "adaptive_tool_routing_trace",
        "next_stage": "llm_primary_agent_brain",
        "incident_features": {
            "fire_detected": True,
            "smoke_detected": True,
            "trapped_people": True,
        },
        "selected_tools": [
            {"tool_id": "input_parser", "required": True, "status": "required"},
            {"tool_id": "4A_rule_filter", "required": True, "status": "required"},
            {"tool_id": "4B_evidence_grounding", "required": True, "status": "required"},
            {"tool_id": "4C_dynamic_state_tools", "required": True, "status": "required"},
            {"tool_id": "llm_primary_agent_brain", "required": True, "status": "required"},
        ],
        "routing_decisions": [
            {"decision_id": "D1", "decision": "stage_1_must_run_first"},
            {"decision_id": "D2", "decision": "4A_rule_filter_required"},
        ],
        "deferred_tools": [],
    }


class TestComposerSupervisorDisplay(unittest.TestCase):
    def test_response_composer_displays_supervisor(self):
        response = compose_response(
            {"agent_brain": minimal_agent_brain(), "supervisor_plan": supervisor_plan()},
            input_text="demo scenario",
        )

        self.assertEqual("response_composer_v2", response.get("stage"))
        briefing = response.get("briefing", {})
        self.assertTrue(briefing.get("supervisor", {}).get("available"))
        self.assertIn("Supervisor Agent", response.get("display_text", ""))

    def test_final_response_composer_displays_supervisor(self):
        response = compose_response(
            {"agent_brain": minimal_agent_brain(), "supervisor_plan": supervisor_plan()},
            input_text="demo scenario",
        )
        final_response = compose_final_response(
            {
                "input": "demo scenario",
                "supervisor_plan": supervisor_plan(),
                "agent_brain": minimal_agent_brain(),
                "response_composer": response,
                "safety_checker": {"status": "pass", "approved_candidate_actions": []},
                "human_in_the_loop": {"status": "completed", "operator_decision": {"final_response_allowed": True}},
            }
        )

        self.assertEqual("final_response_composer_v2", final_response.get("stage"))
        self.assertTrue(final_response.get("final_response", {}).get("supervisor", {}).get("available"))
        self.assertIn("Supervisor Agent", final_response.get("display_text", ""))


if __name__ == "__main__":
    unittest.main()
