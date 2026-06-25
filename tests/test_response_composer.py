import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.response_composer import compose_response


class TestResponseComposer(unittest.TestCase):
    def sample_agent_brain_result(self):
        return {
            "stage": "agent_brain_v1",
            "mode": "deterministic_evidence_fusion",
            "situation_summary": {
                "risk_level": "high",
                "scenario_type": "fire_emergency",
                "building_name": "购物中心A",
                "building_type": "large_commercial_complex",
                "floor": "3F",
                "area_type": "electrical_room",
                "fire_type": "electrical_fire",
                "smoke_level": "high",
                "possible_trapped_people": True,
                "has_blocked_route": True,
                "human_confirmation_required": True,
            },
            "critical_findings": [
                {
                    "finding_id": "FINDING_HIGH_RISK",
                    "severity": "high",
                    "title": "High-risk fire emergency detected",
                    "source": "risk_assessor",
                },
                {
                    "finding_id": "FINDING_STALE_DYNAMIC_STATE",
                    "severity": "medium",
                    "title": "Some dynamic state data is stale",
                    "source": "4C_dynamic_tools",
                },
            ],
            "candidate_actions": [
                {
                    "action_id": "ACT_ROUTE_AVOID_BLOCKED",
                    "action_type": "route_management",
                    "priority": "immediate",
                    "title": "Avoid using confirmed blocked evacuation route",
                    "targets": ["east_evacuation_route"],
                    "supporting_rule_ids": ["SAFETY_0086"],
                    "supporting_evidence_chunk_ids": ["CHK_001"],
                    "requires_human_confirmation": True,
                }
            ],
            "blocked_actions": [
                {
                    "blocked_action_id": "BLOCK_USE_BLOCKED_ROUTE",
                    "severity": "critical",
                    "title": "Do not use confirmed blocked evacuation route",
                    "targets": ["east_evacuation_route"],
                }
            ],
            "missing_confirmations": [
                {
                    "confirmation_id": "CONFIRM_TRAPPED_PEOPLE",
                    "priority": "immediate",
                    "question": "Are there trapped people?",
                    "reason": "Possible trapped people.",
                },
                {
                    "confirmation_id": "CONFIRM_STALE_west_evacuation_route",
                    "priority": "high",
                    "question": "Refresh stale route.",
                    "reason": "Route state is stale.",
                },
            ],
            "evidence_used": {
                "top_rules": [
                    {
                        "id": "SAFETY_0086",
                        "title": "中华人民共和国消防法",
                        "source_chunk_id": "CHK_RULE",
                    }
                ],
                "top_evidence": [
                    {
                        "chunk_id": "CHK_001",
                        "title": "大型商业综合体消防安全管理规则",
                        "page_start": 9,
                        "page_end": 9,
                        "matched_triples": [
                            {
                                "text": "疏散通道 requires_status 畅通",
                            }
                        ],
                    }
                ],
            },
            "dynamic_state_used": {
                "routes": {
                    "east_evacuation_route": {
                        "status": "blocked",
                        "source": "incident_parser",
                        "confidence": 0.9,
                        "is_stale": False,
                    },
                    "west_evacuation_route": {
                        "status": "available",
                        "source": "mock_dynamic_state",
                        "confidence": 0.65,
                        "is_stale": True,
                    },
                },
                "stale_data_warnings": [
                    {
                        "item_id": "west_evacuation_route",
                    }
                ],
                "dynamic_kg_summary": {
                    "node_count": 39,
                    "edge_count": 39,
                    "stale_warning_count": 5,
                },
            },
            "requires_human_confirmation": True,
        }

    def test_compose_response_returns_briefing(self):
        result = compose_response(
            self.sample_agent_brain_result(),
            input_text="购物中心A三楼电气间起火。",
        )

        self.assertEqual(result["stage"], "response_composer_v1")
        self.assertEqual(result["mode"], "structured_commander_briefing")
        self.assertTrue(result["briefing"]["requires_human_confirmation"])

        display_text = result["display_text"]
        self.assertIn("消防应急 Agent Brain 展示摘要", display_text)
        self.assertIn("候选行动", display_text)
        self.assertIn("禁止行动", display_text)
        self.assertIn("待人工确认", display_text)
        self.assertIn("疏散通道 requires_status 畅通", display_text)

    def test_compose_response_accepts_wrapped_payload(self):
        wrapped = {
            "input": "测试输入",
            "agent_brain": self.sample_agent_brain_result(),
        }

        result = compose_response(wrapped, input_text=wrapped["input"])

        self.assertEqual(result["stage"], "response_composer_v1")
        self.assertEqual(
            result["briefing"]["situation"]["fire_type"],
            "electrical_fire",
        )


if __name__ == "__main__":
    unittest.main()