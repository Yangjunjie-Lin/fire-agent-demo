import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.assessment.risk_assessment import (  # noqa: E402
    run_risk_confidence_assessment,
)


def _factor_score(result, factor_name):
    for factor in result["risk_factors"] + result["confidence_factors"]:
        if factor["factor"] == factor_name:
            return factor["score"]

    raise AssertionError(f"factor not found: {factor_name}")


class TestRiskConfidenceAssessment(unittest.TestCase):
    def sample_payload(self):
        return {
            "structured_incident": {
                "scenario_type": "fire_emergency",
                "incident": {
                    "fire_detected": True,
                    "fire_type": "electrical_fire",
                    "smoke_level": "high",
                    "people_status": {
                        "possible_trapped_people": True,
                        "injured_people": False,
                        "mentioned_people_count": 2,
                    },
                },
                "route_status": {
                    "has_blocked_route": True,
                    "blocked_routes": [
                        {
                            "route_id": "east_evacuation_route",
                            "direction": "east",
                            "route_type": "evacuation_route",
                        }
                    ],
                },
                "human_confirmation_required": True,
            },
            "rule_matches": {
                "matches": [
                    {
                        "id": "SAFETY_0086",
                        "priority": "high",
                        "rule_type": "prohibition",
                        "source_chunk_id": "CHK_RULE_001",
                    }
                ]
            },
            "evidence_results": {
                "matches": [
                    {
                        "chunk_id": "CHK_EVIDENCE_001",
                        "score": 48.0,
                        "matched_triples": [
                            {
                                "triple_id": "TRIPLE_001",
                                "text": "疏散通道 requires_status 畅通",
                            }
                        ],
                        "graph_paths": [
                            {
                                "via_entity": "疏散通道",
                                "relation": "requires_status",
                            }
                        ],
                    }
                ]
            },
            "tool_results": {
                "tool_results": {
                    "get_route_status": {
                        "results": {
                            "east_evacuation_route": {
                                "status": "blocked",
                                "confidence": 0.9,
                                "is_stale": False,
                            },
                            "west_evacuation_route": {
                                "status": "available",
                                "confidence": 0.65,
                                "is_stale": False,
                            },
                        }
                    },
                    "get_sensor_status": {
                        "results": {
                            "3F_electrical_room": {
                                "status": "high",
                                "smoke_level": "high",
                                "confidence": 0.78,
                                "is_stale": False,
                            }
                        }
                    },
                    "get_equipment_status": {
                        "results": {
                            "sprinkler_system": {
                                "status": "failed",
                                "confidence": 0.4,
                                "is_stale": False,
                            },
                            "smoke_exhaust_system": {
                                "status": "unknown",
                                "confidence": 0.3,
                                "is_stale": False,
                            },
                        }
                    },
                    "get_resource_status": {
                        "results": {
                            "medical_team": {
                                "status": "standby_required",
                                "confidence": 0.75,
                                "is_stale": False,
                            }
                        }
                    },
                    "get_occupancy_status": {
                        "results": {
                            "occupant_zone_3F_east": {
                                "status": "confirmed",
                                "trapped_people_estimate": 2,
                                "confidence": 0.9,
                                "is_stale": False,
                            }
                        }
                    },
                },
                "stale_data_warnings": [],
                "requires_human_confirmation": True,
            },
        }

    def test_confirmed_trapped_occupants_raise_life_safety_risk(self):
        result = run_risk_confidence_assessment(self.sample_payload())

        self.assertEqual(result["stage"], "risk_confidence_assessment_v1")
        self.assertEqual(result["mode"], "deterministic_rule_based_scoring")
        self.assertGreaterEqual(_factor_score(result, "life_safety"), 0.9)
        self.assertIn(result["risk_level"], {"high", "critical"})

    def test_dynamic_hazards_raise_dynamic_hazard_score(self):
        result = run_risk_confidence_assessment(self.sample_payload())

        self.assertGreaterEqual(_factor_score(result, "dynamic_hazard"), 0.8)

        dynamic_reason = next(
            factor["reason"]
            for factor in result["risk_factors"]
            if factor["factor"] == "dynamic_hazard"
        )

        self.assertIn("blocked route", dynamic_reason)
        self.assertIn("failed equipment", dynamic_reason)
        self.assertIn("high smoke", dynamic_reason)

    def test_risk_assessment_splits_hazard_and_uncertainty_flags(self):
        result = run_risk_confidence_assessment(self.sample_payload())

        self.assertIn("hazard_flags", result)
        self.assertIn("uncertainty_flags", result)
        self.assertIn("all_risk_signals", result)

        self.assertIn("route_status_blocked", result["hazard_flags"])
        self.assertIn("equipment_status_failed", result["hazard_flags"])
        self.assertIn("high_smoke_detected", result["hazard_flags"])

        self.assertIn("equipment_status_unknown", result["uncertainty_flags"])

        self.assertNotIn("route_status_blocked", result["uncertainty_flags"])
        self.assertNotIn("equipment_status_failed", result["uncertainty_flags"])

        self.assertEqual(
            result["all_risk_signals"],
            result["hazard_flags"] + result["uncertainty_flags"],
        )

    def test_stale_state_lowers_confidence_and_adds_uncertainty_flag(self):
        payload = self.sample_payload()
        payload["tool_results"]["tool_results"]["get_route_status"]["results"][
            "west_evacuation_route"
        ]["is_stale"] = True
        payload["tool_results"]["stale_data_warnings"] = [
            {
                "tool": "get_route_status",
                "item_id": "west_evacuation_route",
                "source": "mock_dynamic_state",
            }
        ]

        result = run_risk_confidence_assessment(payload)

        self.assertLess(_factor_score(result, "freshness"), 1.0)
        self.assertIn("route_status_stale", result["uncertainty_flags"])

    def test_possible_occupancy_is_not_treated_as_confirmed(self):
        payload = self.sample_payload()
        occupancy = payload["tool_results"]["tool_results"]["get_occupancy_status"][
            "results"
        ]["occupant_zone_3F_east"]
        occupancy["status"] = "possible"

        result = run_risk_confidence_assessment(payload)

        self.assertLess(_factor_score(result, "life_safety"), 0.9)
        self.assertIn(
            "occupancy_possible_not_confirmed",
            result["uncertainty_flags"],
        )

    def test_human_confirmation_improves_confidence(self):
        payload_without_confirmation = self.sample_payload()
        result_without_confirmation = run_risk_confidence_assessment(
            payload_without_confirmation
        )

        payload_with_confirmation = self.sample_payload()
        payload_with_confirmation["human_in_the_loop"] = {
            "status": "human_confirmed",
            "summary": {
                "confirmation_task_count": 2,
                "approved_count": 2,
                "pending_count": 0,
                "rejected_count": 0,
            },
        }

        result_with_confirmation = run_risk_confidence_assessment(
            payload_with_confirmation
        )

        self.assertGreater(
            _factor_score(result_with_confirmation, "human_confirmation"),
            _factor_score(result_without_confirmation, "human_confirmation"),
        )
        self.assertGreater(
            result_with_confirmation["confidence_score"],
            result_without_confirmation["confidence_score"],
        )

    def test_high_risk_low_confidence_produces_hitl_decision_gate(self):
        payload = self.sample_payload()

        for _, tool_output in payload["tool_results"]["tool_results"].items():
            for item in tool_output["results"].values():
                item["confidence"] = 0.2
                item["is_stale"] = True

        payload["tool_results"]["stale_data_warnings"] = [
            {
                "tool": "get_route_status",
                "item_id": "east_evacuation_route",
                "source": "mock_dynamic_state",
            },
            {
                "tool": "get_sensor_status",
                "item_id": "3F_electrical_room",
                "source": "mock_sensor_state",
            },
            {
                "tool": "get_equipment_status",
                "item_id": "sprinkler_system",
                "source": "mock_dynamic_state",
            },
        ]

        result = run_risk_confidence_assessment(payload)

        self.assertIn(result["risk_level"], {"high", "critical"})
        self.assertLess(result["confidence_score"], 0.6)
        self.assertEqual(
            result["decision_gate"],
            "high_risk_low_confidence_requires_human_confirmation",
        )


if __name__ == "__main__":
    unittest.main()
