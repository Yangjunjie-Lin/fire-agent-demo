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

from fire_agent_demo.dynamic_state.seed import seed_dynamic_state_demo_db
from fire_agent_demo.dynamic_state.simulator import apply_fireground_update_scenario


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

    def test_secure_pipeline_can_use_sqlite_dynamic_state_backend(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "dynamic_state.sqlite"
            audit_path = Path(tmpdir) / "secure_pipeline_sqlite_state.jsonl"

            seed_dynamic_state_demo_db(db_path)
            apply_fireground_update_scenario(db_path)

            result = run_secure_full_pipeline_demo(
                scenario=DEFAULT_SCENARIO,
                approve_all=True,
                audit_path=audit_path,
                dynamic_state_backend="sqlite",
                dynamic_state_db_path=db_path,
            )

            agent_pipeline = result["agent_pipeline"]
            tool_results = agent_pipeline["behavior"]["tool_results"]

            self.assertEqual(tool_results["dynamic_state_backend"], "sqlite")
            self.assertEqual(tool_results["state_source"], str(db_path))
            self.assertEqual(
                tool_results["tool_mode"],
                "sqlite_dynamic_tools_with_state_store_and_dynamic_kg",
            )

            equipment_results = tool_results["tool_results"]["get_equipment_status"][
                "results"
            ]
            self.assertEqual(
                equipment_results["smoke_exhaust_system"]["status"],
                "operational",
            )
            self.assertEqual(
                equipment_results["sprinkler_system"]["status"],
                "failed",
            )
            resource_results = tool_results["tool_results"]["get_resource_status"][
                "results"
            ]
            self.assertEqual(resource_results["medical_team"]["status"], "dispatched")
            self.assertEqual(
                resource_results["search_and_rescue_team"]["status"],
                "ready",
            )
            self.assertEqual(
                resource_results["fire_response_team"]["status"],
                "on_scene",
            )
            self.assertEqual(
                resource_results["medical_team"]["source"],
                "sqlite_dynamic_state",
            )

            occupancy_results = tool_results["tool_results"]["get_occupancy_status"][
                "results"
            ]
            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"]["status"],
                "confirmed",
            )
            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"][
                    "trapped_people_estimate"
                ],
                2,
            )
            self.assertEqual(
                occupancy_results["occupant_zone_3F_east"]["source"],
                "sqlite_dynamic_state",
            )

            dynamic_signals = tool_results["dynamic_risk_signals"]
            self.assertIn("trapped_people_confirmed", dynamic_signals)
            self.assertIn("trapped_people_count_confirmed", dynamic_signals)

            self.assertEqual(
                agent_pipeline["final_response_composer"]["final_status"],
                "final_assistive_response_ready",
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"][
                    "real_world_execution_allowed"
                ]
            )

            response_payload = result["operator_response_verification"]["payload"]
            self.assertEqual(response_payload["dynamic_state_backend"], "sqlite")
            self.assertEqual(response_payload["dynamic_state_source"], str(db_path))
            self.assertTrue(result["audit"]["valid"])

    def test_secure_pipeline_supports_hybrid_agent_brain_fallback(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            audit_path = Path(tmpdir) / "secure_pipeline_hybrid_brain.jsonl"

            result = run_secure_full_pipeline_demo(
                scenario=DEFAULT_SCENARIO,
                approve_all=True,
                audit_path=audit_path,
                agent_brain_mode="hybrid_llm",
                enable_llm_agent_brain=False,
            )

            agent_pipeline = result["agent_pipeline"]
            agent_brain = agent_pipeline["agent_brain"]

            self.assertEqual(agent_brain["stage"], "agent_brain_v2")
            self.assertEqual(agent_brain["mode"], "hybrid_llm_analysis")
            self.assertEqual(agent_brain["llm_status"], "skipped")
            self.assertTrue(agent_brain["fallback_used"])

            self.assertEqual(
                agent_pipeline["safety_checker"]["status"],
                "pass_with_human_confirmation",
            )
            self.assertEqual(
                agent_pipeline["final_response_composer"]["final_status"],
                "final_assistive_response_ready",
            )
            self.assertFalse(
                agent_pipeline["final_response_composer"][
                    "real_world_execution_allowed"
                ]
            )

            response_payload = result["operator_response_verification"]["payload"]
            self.assertEqual(response_payload["agent_brain_mode"], "hybrid_llm_analysis")
            self.assertEqual(response_payload["agent_brain_llm_status"], "skipped")
            self.assertTrue(response_payload["agent_brain_fallback_used"])

            self.assertTrue(result["audit"]["valid"])


if __name__ == "__main__":
    unittest.main()
