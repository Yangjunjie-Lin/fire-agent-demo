import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.safety_checker import run_safety_checker


class TestSafetyChecker(unittest.TestCase):
    def sample_agent_brain_result(self):
        return {
            "stage": "agent_brain_v1",
            "mode": "deterministic_evidence_fusion",
            "situation_summary": {
                "risk_level": "high",
                "fire_type": "electrical_fire",
                "smoke_level": "high",
                "possible_trapped_people": True,
                "has_blocked_route": True,
                "blocked_routes": [
                    {
                        "route_id": "east_evacuation_route",
                    }
                ],
                "human_confirmation_required": True,
            },
            "candidate_actions": [
                {
                    "action_id": "ACT_ROUTE_AVOID_BLOCKED",
                    "priority": "immediate",
                    "targets": ["east_evacuation_route"],
                    "supporting_rule_ids": ["SAFETY_0086"],
                    "supporting_evidence_chunk_ids": ["CHK_001"],
                    "requires_human_confirmation": True,
                },
                {
                    "action_id": "ACT_ROUTE_REFRESH_STALE",
                    "priority": "immediate",
                    "targets": ["west_evacuation_route"],
                    "supporting_rule_ids": ["SAFETY_0086"],
                    "supporting_evidence_chunk_ids": ["CHK_001"],
                    "requires_human_confirmation": True,
                },
                {
                    "action_id": "ACT_ELECTRICAL_POWER_CHECK",
                    "priority": "high",
                    "targets": ["power_cutoff"],
                    "supporting_rule_ids": ["SAFETY_0086"],
                    "supporting_evidence_chunk_ids": ["CHK_001"],
                    "requires_human_confirmation": True,
                },
                {
                    "action_id": "ACT_SMOKE_PROTECTION_CHECK",
                    "priority": "high",
                    "targets": ["respiratory_protection", "smoke_exhaust_system"],
                    "supporting_rule_ids": ["SAFETY_0086"],
                    "supporting_evidence_chunk_ids": ["CHK_001"],
                    "requires_human_confirmation": True,
                },
            ],
            "blocked_actions": [
                {
                    "blocked_action_id": "BLOCK_USE_BLOCKED_ROUTE",
                    "severity": "critical",
                    "targets": ["east_evacuation_route"],
                },
                {
                    "blocked_action_id": "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
                    "severity": "critical",
                    "targets": ["electrical_fire"],
                },
                {
                    "blocked_action_id": "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION",
                    "severity": "critical",
                    "targets": ["high_smoke_area"],
                },
            ],
            "missing_confirmations": [
                {
                    "confirmation_id": "CONFIRM_TRAPPED_PEOPLE",
                    "priority": "immediate",
                }
            ],
            "dynamic_state_used": {
                "routes": {
                    "east_evacuation_route": {
                        "status": "blocked",
                        "is_stale": False,
                    },
                    "west_evacuation_route": {
                        "status": "available",
                        "is_stale": True,
                    },
                },
                "stale_data_warnings": [
                    {
                        "item_id": "west_evacuation_route",
                    },
                    {
                        "item_id": "smoke_exhaust_system",
                    },
                ],
            },
            "requires_human_confirmation": True,
        }

    def test_safety_checker_passes_with_human_confirmation(self):
        result = run_safety_checker(self.sample_agent_brain_result())

        self.assertEqual(result["stage"], "safety_checker_v1")
        self.assertEqual(result["mode"], "deterministic_action_safety_gate")
        self.assertEqual(result["status"], "pass_with_human_confirmation")
        self.assertTrue(result["requires_human_confirmation"])
        self.assertEqual(result["summary"]["actions_requiring_revision_count"], 0)
        self.assertGreater(result["summary"]["approved_candidate_action_count"], 0)

    def test_safety_checker_flags_blocked_route_dependency(self):
        payload = self.sample_agent_brain_result()
        payload["candidate_actions"].append(
            {
                "action_id": "ACT_UNSAFE_USE_BLOCKED_ROUTE",
                "priority": "immediate",
                "targets": ["east_evacuation_route"],
                "supporting_rule_ids": ["SAFETY_0086"],
                "supporting_evidence_chunk_ids": ["CHK_001"],
                "requires_human_confirmation": True,
            }
        )

        result = run_safety_checker(payload)

        self.assertEqual(result["status"], "requires_revision")
        self.assertIn(
            "ACT_UNSAFE_USE_BLOCKED_ROUTE",
            result["actions_requiring_revision"],
        )

    def test_safety_checker_flags_missing_electrical_gate(self):
        payload = self.sample_agent_brain_result()
        payload["candidate_actions"] = [
            item
            for item in payload["candidate_actions"]
            if item["action_id"] != "ACT_ELECTRICAL_POWER_CHECK"
        ]

        result = run_safety_checker(payload)

        self.assertEqual(result["status"], "requires_revision")

        finding_ids = {
            item["finding_id"] for item in result["safety_findings"]
        }

        self.assertIn("CHECK_MISSING_ELECTRICAL_POWER_CHECK", finding_ids)

    def test_safety_checker_accepts_wrapped_payload(self):
        wrapped = {
            "agent_brain": self.sample_agent_brain_result(),
        }

        result = run_safety_checker(wrapped)

        self.assertEqual(result["stage"], "safety_checker_v1")
        self.assertEqual(result["status"], "pass_with_human_confirmation")


if __name__ == "__main__":
    unittest.main()