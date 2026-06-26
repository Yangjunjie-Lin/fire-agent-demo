import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop


class TestHumanInTheLoop(unittest.TestCase):
    def sample_safety_result(self):
        return {
            "stage": "safety_checker_v1",
            "mode": "deterministic_action_safety_gate",
            "status": "pass_with_human_confirmation",
            "required_confirmations": [
                {
                    "confirmation_id": "CONFIRM_TRAPPED_PEOPLE",
                    "priority": "immediate",
                    "question": "Are there trapped people? What are their location and count?",
                    "reason": "Possible trapped people require confirmation.",
                },
                {
                    "confirmation_id": "CONFIRM_POWER_ISOLATION",
                    "priority": "high",
                    "question": "Has power been isolated, or can it be safely isolated?",
                    "reason": "Electrical fire response depends on power isolation.",
                },
            ],
            "blocked_actions_enforced": [
                {
                    "blocked_action_id": "BLOCK_USE_BLOCKED_ROUTE",
                    "severity": "critical",
                    "title": "Do not use confirmed blocked evacuation route",
                    "reason": "The route is confirmed blocked.",
                    "targets": ["east_evacuation_route"],
                }
            ],
            "requires_human_confirmation": True,
        }

    def test_human_gate_waits_when_no_responses(self):
        result = run_human_in_the_loop(self.sample_safety_result())

        self.assertEqual(result["stage"], "human_in_the_loop_v1")
        self.assertEqual(result["status"], "awaiting_human_confirmation")
        self.assertEqual(result["summary"]["confirmation_task_count"], 2)
        self.assertEqual(result["summary"]["pending_count"], 2)
        self.assertFalse(result["operator_decision"]["final_response_allowed"])
        self.assertFalse(result["operator_decision"]["real_world_execution_allowed"])
        self.assertEqual(result["next_stage"], "operator_review")

    def test_human_gate_allows_final_response_after_approvals(self):
        result = run_human_in_the_loop(
            self.sample_safety_result(),
            human_responses={
                "CONFIRM_TRAPPED_PEOPLE": {
                    "status": "approved",
                    "operator": "demo_operator",
                    "note": "Confirmed by field team.",
                },
                "CONFIRM_POWER_ISOLATION": "confirmed",
            },
        )

        self.assertEqual(result["status"], "human_confirmed")
        self.assertEqual(result["summary"]["approved_count"], 2)
        self.assertEqual(result["summary"]["pending_count"], 0)
        self.assertTrue(result["operator_decision"]["final_response_allowed"])
        self.assertFalse(result["operator_decision"]["real_world_execution_allowed"])
        self.assertEqual(result["next_stage"], "final_response_composer")

    def test_human_gate_rejects_when_any_confirmation_rejected(self):
        result = run_human_in_the_loop(
            self.sample_safety_result(),
            human_responses={
                "CONFIRM_TRAPPED_PEOPLE": "rejected",
                "CONFIRM_POWER_ISOLATION": "confirmed",
            },
        )

        self.assertEqual(result["status"], "rejected_or_needs_revision")
        self.assertEqual(result["summary"]["rejected_count"], 1)
        self.assertFalse(result["operator_decision"]["final_response_allowed"])
        self.assertEqual(result["next_stage"], "agent_brain_revision")

    def test_human_gate_accepts_wrapped_payload(self):
        wrapped = {
            "safety_checker": self.sample_safety_result(),
        }

        result = run_human_in_the_loop(wrapped)

        self.assertEqual(result["stage"], "human_in_the_loop_v1")
        self.assertEqual(result["status"], "awaiting_human_confirmation")

    def test_human_gate_handles_no_confirmation_required(self):
        safety_result = {
            "stage": "safety_checker_v1",
            "status": "pass",
            "required_confirmations": [],
            "blocked_actions_enforced": [],
            "requires_human_confirmation": False,
        }

        result = run_human_in_the_loop(safety_result)

        self.assertEqual(result["status"], "human_confirmation_not_required")
        self.assertTrue(result["operator_decision"]["final_response_allowed"])
        self.assertFalse(result["operator_decision"]["real_world_execution_allowed"])
        self.assertEqual(result["next_stage"], "final_response_composer")


if __name__ == "__main__":
    unittest.main()