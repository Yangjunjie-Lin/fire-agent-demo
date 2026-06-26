import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.agent.secure_orchestrator import (
    DEFAULT_SCENARIO,
    run_secure_full_pipeline_demo,
)


from fire_agent_demo.security.key_manager import (
    ensure_demo_key_material,
    load_demo_identities,
)


class TestSecureOrchestrator(unittest.TestCase):
    def test_secure_pipeline_waits_for_human_confirmation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            audit_path = Path(tmpdir) / "secure_pipeline_pending.jsonl"

            result = run_secure_full_pipeline_demo(
                scenario=DEFAULT_SCENARIO,
                approve_all=False,
                audit_path=audit_path,
            )

            self.assertEqual(result["stage"], "secure_full_pipeline_demo_v1")
            self.assertEqual(result["status"], "completed")

            self.assertTrue(result["request_verification"]["valid"])
            self.assertTrue(result["request_verification"]["decrypted"])
            self.assertTrue(result["request_verification"]["signature_valid"])

            self.assertTrue(result["operator_response_verification"]["valid"])
            self.assertTrue(result["operator_response_verification"]["decrypted"])
            self.assertTrue(
                result["operator_response_verification"]["signature_valid"]
            )

            agent_pipeline = result["agent_pipeline"]
            self.assertEqual(
                agent_pipeline["human_in_the_loop"]["status"],
                "awaiting_human_confirmation",
            )
            self.assertEqual(
                agent_pipeline["final_response_composer"]["final_status"],
                "awaiting_human_confirmation",
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"]["final_response_allowed"]
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"][
                    "real_world_execution_allowed"
                ]
            )

            self.assertTrue(result["audit"]["valid"])
            self.assertEqual(result["audit"]["reason"], "ok")
            self.assertGreaterEqual(result["audit"]["event_count"], 8)

    def test_secure_pipeline_allows_final_response_after_approval(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            audit_path = Path(tmpdir) / "secure_pipeline_approved.jsonl"

            result = run_secure_full_pipeline_demo(
                scenario=DEFAULT_SCENARIO,
                approve_all=True,
                audit_path=audit_path,
            )

            agent_pipeline = result["agent_pipeline"]

            self.assertTrue(result["request_verification"]["valid"])
            self.assertTrue(result["operator_response_verification"]["valid"])

            self.assertEqual(
                agent_pipeline["human_in_the_loop"]["status"],
                "human_confirmed",
            )
            self.assertEqual(
                agent_pipeline["final_response_composer"]["final_status"],
                "final_assistive_response_ready",
            )
            self.assertTrue(
                agent_pipeline["final_response_composer"]["final_response_allowed"]
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"][
                    "real_world_execution_allowed"
                ]
            )

            self.assertTrue(result["audit"]["valid"])
            self.assertEqual(result["audit"]["reason"], "ok")
            self.assertGreaterEqual(result["audit"]["event_count"], 8)

    def test_secure_pipeline_blocks_when_confirmation_rejected(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            audit_path = Path(tmpdir) / "secure_pipeline_rejected.jsonl"

            result = run_secure_full_pipeline_demo(
                scenario=DEFAULT_SCENARIO,
                approve_all=True,
                reject_confirmation_ids=["CONFIRM_POWER_ISOLATION"],
                audit_path=audit_path,
            )

            agent_pipeline = result["agent_pipeline"]

            self.assertTrue(result["request_verification"]["valid"])
            self.assertTrue(result["operator_response_verification"]["valid"])

            self.assertEqual(
                agent_pipeline["human_in_the_loop"]["status"],
                "rejected_or_needs_revision",
            )
            self.assertEqual(
                agent_pipeline["final_response_composer"]["final_status"],
                "blocked_by_human_review",
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"]["final_response_allowed"]
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"][
                    "real_world_execution_allowed"
                ]
            )

            self.assertTrue(result["audit"]["valid"])
            self.assertEqual(result["audit"]["reason"], "ok")
            self.assertGreaterEqual(result["audit"]["event_count"], 8)
            
    def test_secure_pipeline_can_use_persisted_demo_keys(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            key_dir = Path(tmpdir) / ".demo_keys"
            audit_path = Path(tmpdir) / "secure_pipeline_with_keys.jsonl"

            ensure_demo_key_material(
                key_dir,
                key_size=2048,
                overwrite=True,
            )
            identities = load_demo_identities(key_dir)

            result = run_secure_full_pipeline_demo(
                scenario=DEFAULT_SCENARIO,
                approve_all=True,
                audit_path=audit_path,
                operator_keys=identities["operator_demo"],
                system_keys=identities["fire_agent_system"],
            )

            self.assertTrue(result["request_verification"]["valid"])
            self.assertTrue(result["operator_response_verification"]["valid"])
            self.assertEqual(
                result["agent_pipeline"]["final_response_composer"]["final_status"],
                "final_assistive_response_ready",
            )
            self.assertTrue(result["audit"]["valid"])


if __name__ == "__main__":
    unittest.main()