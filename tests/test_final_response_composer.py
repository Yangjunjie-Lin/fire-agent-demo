import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.final_response_composer import compose_final_response


class TestFinalResponseComposer(unittest.TestCase):
    def sample_payload(self, human_confirmed=True):
        hitl_status = "human_confirmed" if human_confirmed else "awaiting_human_confirmation"
        final_allowed = human_confirmed
        task_status = "approved" if human_confirmed else "pending"

        return {
            "input": "购物中心A三楼电气间起火。",
            "response_composer": {
                "briefing": {
                    "situation": {
                        "risk_level": "high",
                        "location": "购物中心A / 3F / electrical_room",
                        "building_type": "large_commercial_complex",
                        "fire_type": "electrical_fire",
                        "smoke_level": "high",
                        "possible_trapped_people": True,
                        "has_blocked_route": True,
                    },
                    "candidate_actions": [
                        {
                            "id": "ACT_ROUTE_AVOID_BLOCKED",
                            "priority": "immediate",
                            "title": "不要使用已确认堵塞的疏散通道",
                            "targets": ["east_evacuation_route"],
                            "supporting_rule_ids": ["SAFETY_0086"],
                            "supporting_evidence_chunk_ids": ["CHK_001"],
                        }
                    ],
                    "blocked_actions": [
                        {
                            "id": "BLOCK_USE_BLOCKED_ROUTE",
                            "severity": "critical",
                            "title": "禁止使用已确认堵塞的疏散通道",
                            "targets": ["east_evacuation_route"],
                        }
                    ],
                    "required_confirmations": [
                        {
                            "id": "CONFIRM_TRAPPED_PEOPLE",
                            "priority": "immediate",
                            "question": "确认是否有人被困",
                        }
                    ],
                    "evidence": {
                        "rules": [
                            "SAFETY_0086 | 中华人民共和国消防法 | CHK_RULE"
                        ],
                        "evidence_sources": [
                            "CHK_001 | 大型商业综合体消防安全管理规则 | p.9"
                        ],
                        "kg_triples": [
                            "疏散通道 requires_status 畅通"
                        ],
                    },
                    "dynamic_state": {
                        "routes": [
                            {
                                "route_id": "east_evacuation_route",
                                "status": "blocked",
                                "confidence": 0.9,
                                "is_stale": False,
                            }
                        ],
                        "stale_items": ["west_evacuation_route"],
                    },
                }
            },
            "safety_checker": {
                "status": "pass_with_human_confirmation",
                "approved_candidate_actions": [
                    {
                        "action_id": "ACT_ROUTE_AVOID_BLOCKED",
                        "priority": "immediate",
                        "title": "Avoid using confirmed blocked evacuation route",
                        "targets": ["east_evacuation_route"],
                        "supporting_rule_ids": ["SAFETY_0086"],
                        "supporting_evidence_chunk_ids": ["CHK_001"],
                    }
                ],
                "blocked_actions_enforced": [
                    {
                        "blocked_action_id": "BLOCK_USE_BLOCKED_ROUTE",
                        "severity": "critical",
                        "title": "Do not use confirmed blocked evacuation route",
                        "targets": ["east_evacuation_route"],
                    }
                ],
            },
            "human_in_the_loop": {
                "status": hitl_status,
                "confirmation_tasks": [
                    {
                        "confirmation_id": "CONFIRM_TRAPPED_PEOPLE",
                        "priority": "immediate",
                        "question": "Are there trapped people?",
                        "status": task_status,
                        "operator": "demo_operator" if human_confirmed else None,
                        "operator_note": "Approved in demo mode." if human_confirmed else None,
                    }
                ],
                "operator_decision": {
                    "final_response_allowed": final_allowed,
                    "real_world_execution_allowed": False,
                },
            },
        }

    def test_final_response_ready_after_human_confirmation(self):
        result = compose_final_response(self.sample_payload(human_confirmed=True))

        self.assertEqual(result["stage"], "final_response_composer_v1")
        self.assertEqual(result["final_status"], "final_assistive_response_ready")
        self.assertTrue(result["final_response_allowed"])
        self.assertFalse(result["real_world_execution_allowed"])
        self.assertIn("最终保留的辅助行动", result["display_text"])
        self.assertIn("安全声明", result["display_text"])

    def test_final_response_blocked_when_waiting_for_human_confirmation(self):
        result = compose_final_response(self.sample_payload(human_confirmed=False))

        self.assertEqual(result["final_status"], "awaiting_human_confirmation")
        self.assertFalse(result["final_response_allowed"])
        self.assertIn("当前不能生成最终处置建议", result["display_text"])
        self.assertIn("仍待确认项", result["display_text"])

    def test_final_response_blocked_by_safety_checker(self):
        payload = self.sample_payload(human_confirmed=True)
        payload["safety_checker"]["status"] = "requires_revision"

        result = compose_final_response(payload)

        self.assertEqual(result["final_status"], "blocked_by_safety_checker")
        self.assertFalse(result["final_response_allowed"])
        self.assertIn("Safety Checker 要求修改", result["gate_reason"])


if __name__ == "__main__":
    unittest.main()