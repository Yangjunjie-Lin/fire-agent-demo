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

    def test_operator_gate_blocks_assistive_response_when_revision_required(self):
        payload = {
            "stage": "agent_brain_v1",
            "mode": "deterministic_evidence_fusion",
            "situation_summary": {
                "risk_level": "low",
                "blocked_routes": [
                    {
                        "route_id": "east_evacuation_route",
                    }
                ],
                "human_confirmation_required": False,
            },
            "candidate_actions": [
                {
                    "action_id": "ACT_UNSAFE_USE_BLOCKED_ROUTE",
                    "priority": "low",
                    "targets": ["east_evacuation_route"],
                    "supporting_rule_ids": ["SAFETY_0086"],
                    "supporting_evidence_chunk_ids": ["CHK_001"],
                    "requires_human_confirmation": False,
                }
            ],
            "blocked_actions": [],
            "missing_confirmations": [],
            "dynamic_state_used": {
                "routes": {
                    "east_evacuation_route": {
                        "status": "blocked",
                        "is_stale": False,
                    }
                }
            },
            "requires_human_confirmation": False,
        }

        result = run_safety_checker(payload)

        self.assertEqual(result["status"], "requires_revision")
        self.assertFalse(result["requires_human_confirmation"])
        self.assertEqual(result["next_stage"], "agent_brain_revision")
        self.assertEqual(
            result["operator_gate"]["assistive_response_status"],
            "requires_revision_before_assistive_response",
        )
        self.assertEqual(
            result["operator_gate"]["field_execution_readiness"],
            "blocked_by_safety_checker_revision_required",
        )
        self.assertEqual(
            result["operator_gate"]["safety_checker_role"],
            "safety_screening_and_decision_support",
        )
        self.assertEqual(
            result["operator_gate"]["execution_authority"],
            "external_authorized_command_structure",
        )
        self.assertFalse(
            result["operator_gate"]["safety_checker_authorizes_execution"]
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

    def test_safety_checker_includes_risk_assessment_policy_fields(self):
        payload = self.sample_agent_brain_result()
        payload["risk_assessment"] = {
            "stage": "risk_confidence_assessment_v1",
            "mode": "deterministic_rule_based_scoring",
            "risk_severity_score": 0.82,
            "risk_level": "critical",
            "confidence_score": 0.58,
            "confidence_level": "medium",
            "uncertainty_flags": [
                "route_status_stale",
                "equipment_status_unknown",
            ],
            "decision_gate": "critical_risk_requires_human_confirmation",
        }
        payload["uncertainty_flags"] = payload["risk_assessment"][
            "uncertainty_flags"
        ]
        payload["decision_gate"] = payload["risk_assessment"]["decision_gate"]

        result = run_safety_checker(payload)

        self.assertEqual(result["stage"], "safety_checker_v1")
        self.assertIn("risk_assessment", result)
        self.assertIn("uncertainty_flags", result)
        self.assertIn("decision_gate", result)

        self.assertEqual(
            result["decision_gate"],
            "critical_risk_requires_human_confirmation",
        )
        self.assertEqual(
            result["summary"]["decision_gate"],
            "critical_risk_requires_human_confirmation",
        )
        self.assertEqual(result["summary"]["risk_severity_score"], 0.82)
        self.assertEqual(result["summary"]["confidence_score"], 0.58)
        self.assertTrue(result["requires_human_confirmation"])

    def test_safety_checker_policy_handles_high_risk_low_confidence(self):
        payload = {
            "stage": "agent_brain_v1",
            "mode": "deterministic_evidence_fusion",
            "situation_summary": {
                "risk_level": "medium",
                "fire_type": None,
                "smoke_level": None,
                "human_confirmation_required": False,
            },
            "risk_assessment": {
                "stage": "risk_confidence_assessment_v1",
                "mode": "deterministic_rule_based_scoring",
                "risk_severity_score": 0.82,
                "risk_level": "critical",
                "confidence_score": 0.42,
                "confidence_level": "low",
                "uncertainty_flags": [
                    "route_status_stale",
                    "occupancy_possible_not_confirmed",
                ],
                "decision_gate": (
                    "high_risk_low_confidence_requires_human_confirmation"
                ),
            },
            "uncertainty_flags": [
                "route_status_stale",
                "occupancy_possible_not_confirmed",
            ],
            "decision_gate": (
                "high_risk_low_confidence_requires_human_confirmation"
            ),
            "candidate_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "dynamic_state_used": {},
            "requires_human_confirmation": False,
        }

        result = run_safety_checker(payload)

        self.assertEqual(result["status"], "pass_with_human_confirmation")
        self.assertTrue(result["requires_human_confirmation"])
        self.assertEqual(result["next_stage"], "human_in_the_loop")

        finding_ids = {
            item["finding_id"] for item in result["safety_findings"]
        }

        self.assertIn(
            "CHECK_HIGH_RISK_LOW_CONFIDENCE_POLICY",
            finding_ids,
        )

        confirmation_ids = {
            item["confirmation_id"]
            for item in result["required_confirmations"]
        }

        self.assertIn(
            "CONFIRM_HIGH_RISK_LOW_CONFIDENCE",
            confirmation_ids,
        )
        self.assertNotIn(
            "CONFIRM_POSSIBLE_OCCUPANCY_FROM_SAFETY_POLICY",
            confirmation_ids,
        )
        self.assertNotIn(
            "CONFIRM_STALE_STATE_FROM_SAFETY_POLICY",
            confirmation_ids,
        )


    def test_safety_checker_policy_adds_uncertainty_confirmations(self):
        payload = {
            "stage": "agent_brain_v1",
            "mode": "deterministic_evidence_fusion",
            "situation_summary": {
                "risk_level": "low",
                "fire_type": None,
                "smoke_level": None,
                "human_confirmation_required": False,
            },
            "risk_assessment": {
                "stage": "risk_confidence_assessment_v1",
                "mode": "deterministic_rule_based_scoring",
                "risk_severity_score": 0.45,
                "risk_level": "medium",
                "confidence_score": 0.48,
                "confidence_level": "low",
                "uncertainty_flags": [
                    "equipment_status_unknown",
                    "sensor_status_stale",
                ],
                "decision_gate": "uncertainty_requires_human_confirmation",
            },
            "uncertainty_flags": [
                "equipment_status_unknown",
                "sensor_status_stale",
            ],
            "decision_gate": "uncertainty_requires_human_confirmation",
            "candidate_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "dynamic_state_used": {},
            "requires_human_confirmation": False,
        }

        result = run_safety_checker(payload)

        self.assertEqual(result["status"], "pass_with_human_confirmation")
        self.assertTrue(result["requires_human_confirmation"])

        confirmation_ids = {
            item["confirmation_id"]
            for item in result["required_confirmations"]
        }

        self.assertIn(
            "CONFIRM_UNCERTAINTY_DECISION_GATE",
            confirmation_ids,
        )
        self.assertNotIn(
            "CONFIRM_STALE_STATE_FROM_SAFETY_POLICY",
            confirmation_ids,
        )
        self.assertNotIn(
            "CONFIRM_UNKNOWN_STATE_FROM_SAFETY_POLICY",
            confirmation_ids,
        )

        finding_ids = {
            item["finding_id"] for item in result["safety_findings"]
        }

        self.assertIn(
            "CHECK_RISK_ASSESSMENT_UNCERTAINTY_FLAGS",
            finding_ids,
        )
        
        self.assertEqual(result["status"], "pass_with_human_confirmation")
        self.assertEqual(result["next_stage"], "human_in_the_loop")
        self.assertEqual(
            result["operator_gate"]["safety_checker_role"],
            "safety_screening_and_decision_support",
        )
        self.assertEqual(
            result["operator_gate"]["execution_authority"],
            "external_authorized_command_structure",
        )
        self.assertFalse(
            result["operator_gate"]["safety_checker_authorizes_execution"]
        )
        self.assertIn(
            "Real-world execution depends on authorized human command",
            result["operator_gate"]["status_meaning"],
        )


if __name__ == "__main__":
    unittest.main()
