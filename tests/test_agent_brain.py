import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.brain import run_agent_brain

class TestAgentBrain(unittest.TestCase):
    def sample_behavior_payload(self):
        return {
            "stage": "behavior_demo_v4",
            "raw_input": "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。",
            "risk_level": "high",
            "human_confirmation_required": True,
            "structured_incident": {
                "scenario_type": "fire_emergency",
                "building": {
                    "name": "购物中心A",
                    "type": "large_commercial_complex",
                    "floor": "3F",
                    "area": {
                        "type": "electrical_room",
                        "mentions": ["电气间"],
                    },
                },
                "incident": {
                    "fire_detected": True,
                    "fire_type": "electrical_fire",
                    "smoke_level": "high",
                    "people_status": {
                        "possible_trapped_people": True,
                        "injured_people": False,
                        "mentioned_people_count": None,
                    },
                },
                "route_status": {
                    "has_blocked_route": True,
                    "blocked_routes": [
                        {
                            "route_id": "east_evacuation_route",
                            "direction": "east",
                            "route_type": "evacuation_route",
                            "blocked_reason": "debris_or_storage_blockage",
                        }
                    ],
                },
                "risk_level": "high",
                "human_confirmation_required": True,
            },
            "routing_decision": {
                "routes": [
                    "4C_dynamic_tools",
                    "4A_cag_rules",
                    "4B_kg_graphrag",
                ],
                "risk_level": "high",
                "requires_human_confirmation": True,
            },
            "rule_matches": {
                "stage": "rule_matcher_v1",
                "matches": [
                    {
                        "id": "SAFETY_0086",
                        "kind": "safety_constraint",
                        "title": "中华人民共和国消防法",
                        "priority": "high",
                        "rule_type": "prohibition",
                        "source_id": "SRC_REG_001",
                        "source_chunk_id": "CHK_0D49422B1AAFBE02",
                        "text": "任何单位、个人不得占用、堵塞、封闭疏散通道、安全出口、消防车通道",
                    }
                ],
            },
            "evidence_results": {
                "stage": "evidence_retriever_v3",
                "retriever_type": "hybrid_vector_graphrag",
                "matches": [
                    {
                        "chunk_id": "CHK_07FA4AB257983876",
                        "title": "大型商业综合体消防安全管理规则",
                        "source_id": "SRC_REG_003",
                        "source_type": "regulation",
                        "page_start": 9,
                        "page_end": 9,
                        "score": 48.401,
                        "matched_triples": [
                            {
                                "triple_id": "TRIPLE_00223",
                                "text": "疏散通道 requires_status 畅通",
                                "subject": "疏散通道",
                                "relation": "requires_status",
                                "object": "畅通",
                                "source_chunk_id": "CHK_07FA4AB257983876",
                            },
                            {
                                "triple_id": "TRIPLE_00224",
                                "text": "安全出口 requires_status 畅通",
                                "subject": "安全出口",
                                "relation": "requires_status",
                                "object": "畅通",
                                "source_chunk_id": "CHK_07FA4AB257983876",
                            },
                        ],
                        "graph_paths": [
                            {
                                "via_entity": "疏散通道",
                                "relation": "requires_status",
                                "source_chunk_id": "CHK_D87CD88F43FDE5C5",
                                "reason": "shared_kg_entity",
                            }
                        ],
                        "text": "大型商业综合体安全出口、疏散通道应保持畅通。",
                    }
                ],
            },
            "tool_results": {
                "stage": "tool_runner_v3",
                "tool_mode": "mock_dynamic_tools_with_state_store_and_dynamic_kg",
                "tool_results": {
                    "get_route_status": {
                        "tool": "get_route_status",
                        "status": "ok",
                        "results": {
                            "east_evacuation_route": {
                                "route_id": "east_evacuation_route",
                                "status": "blocked",
                                "blocked_reason": "debris_or_storage_blockage",
                                "source": "incident_parser",
                                "confidence": 0.9,
                                "is_stale": False,
                            },
                            "west_evacuation_route": {
                                "route_id": "west_evacuation_route",
                                "status": "available",
                                "source": "mock_dynamic_state",
                                "confidence": 0.65,
                                "is_stale": True,
                            },
                        },
                    },
                    "get_sensor_status": {
                        "tool": "get_sensor_status",
                        "status": "ok",
                        "results": {
                            "3F_electrical_room": {
                                "fire_detected": True,
                                "fire_type": "electrical_fire",
                                "smoke_level": "high",
                                "source": "mock_sensor_state",
                                "confidence": 0.78,
                                "is_stale": True,
                            }
                        },
                    },
                    "get_equipment_status": {
                        "tool": "get_equipment_status",
                        "status": "ok",
                        "results": {
                            "power_cutoff": {
                                "status": "recommended_check",
                                "source": "incident_parser",
                                "confidence": 0.75,
                                "is_stale": False,
                            },
                            "respiratory_protection": {
                                "status": "required_check",
                                "source": "incident_parser",
                                "confidence": 0.8,
                                "is_stale": False,
                            },
                            "smoke_exhaust_system": {
                                "status": "unknown",
                                "source": "mock_dynamic_state",
                                "confidence": 0.3,
                                "is_stale": True,
                            },
                        },
                    },
                    "get_resource_status": {
                        "tool": "get_resource_status",
                        "status": "ok",
                        "results": {
                            "medical_team": {
                                "status": "standby_required",
                                "source": "mock_dispatch_state",
                                "confidence": 0.75,
                                "is_stale": False,
                            },
                            "evacuation_team": {
                                "status": "dispatch_required",
                                "source": "mock_dispatch_state",
                                "confidence": 0.8,
                                "is_stale": False,
                            },
                        },
                    },
                    "get_occupancy_status": {
                        "tool": "get_occupancy_status",
                        "status": "ok",
                        "results": {
                            "occupant_zone_3F_east": {
                                "zone_id": "occupant_zone_3F_east",
                                "status": "confirmed",
                                "trapped_people_estimate": 2,
                                "source": "sqlite_dynamic_state",
                                "confidence": 0.9,
                                "is_stale": False,
                            },
                        },
                    },
                },
                "dynamic_risk_signals": [
                    "electrical_equipment_risk",
                    "high_smoke_confirmed",
                    "possible_rescue_required",
                    "route_blocked_confirmed",
                    "trapped_people_confirmed",
                    "trapped_people_count_confirmed",
                ],
                "stale_data_warnings": [
                    {
                        "tool": "get_route_status",
                        "item_id": "west_evacuation_route",
                        "source": "mock_dynamic_state",
                    },
                    {
                        "tool": "get_sensor_status",
                        "item_id": "3F_electrical_room",
                        "source": "mock_sensor_state",
                    },
                    {
                        "tool": "get_equipment_status",
                        "item_id": "smoke_exhaust_system",
                        "source": "mock_dynamic_state",
                    },
                ],
                "dynamic_kg_update": {
                    "summary": {
                        "node_count": 39,
                        "edge_count": 39,
                        "dynamic_risk_signal_count": 5,
                        "stale_warning_count": 5,
                        "stale_state_node_count": 5,
                    }
                },
                "requires_human_confirmation": True,
            },
        }

    def test_agent_brain_generates_structured_plan(self):
        result = run_agent_brain(self.sample_behavior_payload())

        self.assertEqual(result["stage"], "agent_brain_v1")
        self.assertEqual(result["mode"], "deterministic_evidence_fusion")
        self.assertTrue(result["requires_human_confirmation"])

        self.assertEqual(result["situation_summary"]["risk_level"], "high")
        self.assertEqual(result["situation_summary"]["fire_type"], "electrical_fire")
        self.assertEqual(result["situation_summary"]["smoke_level"], "high")

        self.assertGreater(len(result["critical_findings"]), 0)
        self.assertGreater(len(result["candidate_actions"]), 0)
        self.assertGreater(len(result["blocked_actions"]), 0)
        self.assertGreater(len(result["missing_confirmations"]), 0)

    def test_agent_brain_blocks_unsafe_actions(self):
        result = run_agent_brain(self.sample_behavior_payload())

        blocked_titles = " ".join(
            item["title"] for item in result["blocked_actions"]
        ).lower()

        self.assertIn("blocked evacuation route", blocked_titles)
        self.assertIn("water suppression", blocked_titles)
        self.assertIn("respiratory protection", blocked_titles)

    def test_agent_brain_uses_evidence_and_dynamic_state(self):
        result = run_agent_brain(self.sample_behavior_payload())

        top_rules = result["evidence_used"]["top_rules"]
        top_evidence = result["evidence_used"]["top_evidence"]
        dynamic_state = result["dynamic_state_used"]

        self.assertEqual(top_rules[0]["id"], "SAFETY_0086")
        self.assertEqual(top_evidence[0]["chunk_id"], "CHK_07FA4AB257983876")
        self.assertIn("east_evacuation_route", dynamic_state["routes"])
        self.assertIn("west_evacuation_route", dynamic_state["routes"])
        self.assertIn("3F_electrical_room", dynamic_state["sensors"])
        self.assertIn("power_cutoff", dynamic_state["equipment"])
        self.assertIn("occupant_zone_3F_east", dynamic_state["occupancy"])
        self.assertGreaterEqual(dynamic_state["dynamic_kg_summary"]["node_count"], 39)

    def test_agent_brain_upgrades_confirmed_occupancy_context(self):
        result = run_agent_brain(self.sample_behavior_payload())

        finding_ids = {
            finding["finding_id"]
            for finding in result["critical_findings"]
        }

        self.assertIn("FINDING_CONFIRMED_TRAPPED_PEOPLE", finding_ids)

        rescue_action = next(
            action
            for action in result["candidate_actions"]
            if action["action_id"] == "ACT_RESCUE_PREPARE"
        )

        action_text = (
            rescue_action["title"]
            + " "
            + rescue_action["description"]
            + " "
            + rescue_action["rationale"]
        ).lower()

        self.assertIn("confirmed", action_text)
        self.assertIn("search_and_rescue_team", rescue_action["targets"])
        self.assertIn("medical_team", rescue_action["targets"])
        self.assertIn("occupant_zone_3F_east", rescue_action["targets"])

        trapped_confirmation = next(
            item
            for item in result["missing_confirmations"]
            if item["confirmation_id"] == "CONFIRM_TRAPPED_PEOPLE"
        )

        confirmation_text = (
            trapped_confirmation["question"]
            + " "
            + trapped_confirmation["reason"]
        ).lower()

        self.assertIn("dynamic occupancy", confirmation_text)
        self.assertIn("field commander", confirmation_text)
        self.assertNotIn("input only says possible", confirmation_text)

    def test_agent_brain_does_not_upgrade_stale_confirmed_occupancy(self):
        payload = self.sample_behavior_payload()
        occupancy_state = (
            payload["tool_results"]["tool_results"]["get_occupancy_status"][
                "results"
            ]["occupant_zone_3F_east"]
        )
        occupancy_state["is_stale"] = True

        result = run_agent_brain(payload)

        finding_ids = {
            finding["finding_id"]
            for finding in result["critical_findings"]
        }

        self.assertNotIn("FINDING_CONFIRMED_TRAPPED_PEOPLE", finding_ids)

        rescue_action = next(
            action
            for action in result["candidate_actions"]
            if action["action_id"] == "ACT_RESCUE_PREPARE"
        )

        self.assertEqual(rescue_action["title"], "Prepare rescue and medical standby")
        self.assertNotIn("occupant_zone_3F_east", rescue_action["targets"])
        self.assertNotIn("search_and_rescue_team", rescue_action["targets"])

        trapped_confirmation = next(
            item
            for item in result["missing_confirmations"]
            if item["confirmation_id"] == "CONFIRM_TRAPPED_PEOPLE"
        )

        confirmation_text = (
            trapped_confirmation["question"]
            + " "
            + trapped_confirmation["reason"]
        ).lower()

        self.assertIn("stale", confirmation_text)
        self.assertIn("refresh", confirmation_text)
        self.assertIn("field commander", confirmation_text)

    def test_agent_brain_handles_empty_payload(self):
        result = run_agent_brain({})

        self.assertEqual(result["stage"], "agent_brain_v1")
        self.assertEqual(result["candidate_actions"], [])
        self.assertEqual(result["blocked_actions"], [])

    def test_agent_brain_includes_risk_assessment_fields(self):
        result = run_agent_brain(self.sample_behavior_payload())

        self.assertIn("risk_assessment", result)
        self.assertIn("hazard_flags", result)
        self.assertIn("uncertainty_flags", result)
        self.assertIn("all_risk_signals", result)
        self.assertIn("decision_gate", result)

        risk_assessment = result["risk_assessment"]

        self.assertEqual(
            risk_assessment["stage"],
            "risk_confidence_assessment_v1",
        )
        self.assertEqual(
            risk_assessment["mode"],
            "deterministic_rule_based_scoring",
        )
        self.assertGreaterEqual(
            risk_assessment["risk_severity_score"],
            0.0,
        )
        self.assertLessEqual(
            risk_assessment["risk_severity_score"],
            1.0,
        )
        self.assertGreaterEqual(
            risk_assessment["confidence_score"],
            0.0,
        )
        self.assertLessEqual(
            risk_assessment["confidence_score"],
            1.0,
        )

        self.assertEqual(
            result["hazard_flags"],
            risk_assessment["hazard_flags"],
        )
        self.assertEqual(
            result["uncertainty_flags"],
            risk_assessment["uncertainty_flags"],
        )
        self.assertEqual(
            result["all_risk_signals"],
            risk_assessment["all_risk_signals"],
        )
        self.assertEqual(
            result["decision_gate"],
            risk_assessment["decision_gate"],
        )

        self.assertIn("route_status_blocked", result["hazard_flags"])
        self.assertIn("high_smoke_detected", result["hazard_flags"])
        self.assertIn("route_status_stale", result["uncertainty_flags"])
        self.assertIn("sensor_status_stale", result["uncertainty_flags"])
        self.assertIn("equipment_status_unknown", result["uncertainty_flags"])

    def test_agent_brain_adds_confirmation_for_high_risk_low_confidence(self):
        payload = self.sample_behavior_payload()

        tool_outputs = payload["tool_results"]["tool_results"]
        for tool_output in tool_outputs.values():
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
                "item_id": "smoke_exhaust_system",
                "source": "mock_dynamic_state",
            },
            {
                "tool": "get_occupancy_status",
                "item_id": "occupant_zone_3F_east",
                "source": "mock_dynamic_state",
            },
        ]

        result = run_agent_brain(payload)

        self.assertEqual(
            result["decision_gate"],
            "high_risk_low_confidence_requires_human_confirmation",
        )

        confirmation_ids = {
            item["confirmation_id"]
            for item in result["missing_confirmations"]
        }

        self.assertIn(
            "CONFIRM_HIGH_RISK_LOW_CONFIDENCE",
            confirmation_ids,
        )
        self.assertIn(
            "CONFIRM_STALE_east_evacuation_route",
            confirmation_ids,
        )
        self.assertIn(
            "CONFIRM_UNKNOWN_smoke_exhaust_system",
            confirmation_ids,
        )
        self.assertNotIn(
            "CONFIRM_STALE_DYNAMIC_STATE_FROM_RISK_ASSESSMENT",
            confirmation_ids,
        )
        self.assertNotIn(
            "CONFIRM_UNKNOWN_DYNAMIC_STATE_FROM_RISK_ASSESSMENT",
            confirmation_ids,
        )

    def test_agent_brain_does_not_generate_confirmed_rescue_for_possible_occupancy(self):
        payload = self.sample_behavior_payload()
        occupancy_state = (
            payload["tool_results"]["tool_results"]["get_occupancy_status"][
                "results"
            ]["occupant_zone_3F_east"]
        )
        occupancy_state["status"] = "possible"
        occupancy_state["is_stale"] = False

        result = run_agent_brain(payload)

        rescue_action = next(
            action
            for action in result["candidate_actions"]
            if action["action_id"] == "ACT_RESCUE_PREPARE"
        )

        rescue_text = (
            rescue_action["title"]
            + " "
            + rescue_action["description"]
            + " "
            + rescue_action["rationale"]
        ).lower()

        self.assertNotIn("confirmed rescue", rescue_text)
        self.assertNotIn("confirmed trapped occupants", rescue_text)
        self.assertNotIn("dynamic occupancy status confirms", rescue_text)

        confirmation_ids = {
            item["confirmation_id"]
            for item in result["missing_confirmations"]
        }

        self.assertIn("CONFIRM_TRAPPED_PEOPLE", confirmation_ids)
        self.assertNotIn("CONFIRM_POSSIBLE_OCCUPANCY", confirmation_ids)
        self.assertIn(
            "occupancy_possible_not_confirmed",
            result["uncertainty_flags"],
        )

    def test_agent_brain_adds_item_level_unknown_confirmations(self):
        payload = self.sample_behavior_payload()
        tool_outputs = payload["tool_results"]["tool_results"]
        tool_outputs["get_route_status"]["results"]["west_evacuation_route"][
            "status"
        ] = "unknown"
        tool_outputs["get_sensor_status"]["results"]["3F_electrical_room"][
            "status"
        ] = "unknown"
        tool_outputs["get_equipment_status"]["results"]["power_cutoff"][
            "status"
        ] = "unknown"

        result = run_agent_brain(payload)

        confirmations = {
            item["confirmation_id"]: item
            for item in result["missing_confirmations"]
        }

        self.assertIn("CONFIRM_UNKNOWN_west_evacuation_route", confirmations)
        self.assertIn("CONFIRM_UNKNOWN_3F_electrical_room", confirmations)
        self.assertIn("CONFIRM_UNKNOWN_power_cutoff", confirmations)
        self.assertIn("CONFIRM_UNKNOWN_smoke_exhaust_system", confirmations)

        power_confirmation = confirmations["CONFIRM_UNKNOWN_power_cutoff"]
        power_text = (
            power_confirmation["question"]
            + " "
            + power_confirmation["reason"]
        )

        self.assertIn("unknown equipment 'power_cutoff'", power_text)
        self.assertIn("dynamic equipment state", power_text)
        self.assertIn("not be treated as reliable until verified", power_text)


if __name__ == "__main__":
    unittest.main()
