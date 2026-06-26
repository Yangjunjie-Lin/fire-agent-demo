import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.security.audit_log import (
    AuditLogger,
    build_audit_event,
    tamper_audit_log_for_demo,
    verify_audit_chain,
)


class TestAuditLog(unittest.TestCase):
    def test_build_audit_event_contains_hashes(self):
        event = build_audit_event(
            stage="agent_brain",
            actor="fire_agent_system",
            action="generate_candidate_actions",
            input_payload={"scenario": "购物中心A三楼电气间起火"},
            output_payload={"risk_level": "high"},
        )

        self.assertEqual(event["audit_version"], "audit_log_v1")
        self.assertEqual(event["stage"], "agent_brain")
        self.assertEqual(event["actor"], "fire_agent_system")
        self.assertIsNotNone(event["input_hash"])
        self.assertIsNotNone(event["output_hash"])
        self.assertEqual(len(event["event_hash"]), 64)

    def test_append_and_verify_audit_chain(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "audit.jsonl"
            logger = AuditLogger(path)

            first = logger.append(
                stage="crypto_auth",
                actor="operator_demo",
                action="submit_signed_encrypted_request",
                input_payload={"scenario": "购物中心A三楼电气间起火"},
                output_payload={"valid": True},
            )

            second = logger.append(
                stage="agent_brain",
                actor="fire_agent_system",
                action="generate_candidate_actions",
                input_payload={"valid": True},
                output_payload={"risk_level": "high"},
            )

            self.assertEqual(second["previous_event_hash"], first["event_hash"])

            result = logger.verify()

            self.assertTrue(result["valid"])
            self.assertEqual(result["reason"], "ok")
            self.assertEqual(result["event_count"], 2)

    def test_tampered_audit_log_fails_verification(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            source_path = Path(tmpdir) / "audit.jsonl"
            tampered_path = Path(tmpdir) / "audit_tampered.jsonl"

            logger = AuditLogger(source_path)

            logger.append(
                stage="crypto_auth",
                actor="operator_demo",
                action="submit_request",
                input_payload={"scenario": "原始场景"},
                output_payload={"valid": True},
            )

            logger.append(
                stage="final_response_composer",
                actor="fire_agent_system",
                action="compose_final_response",
                input_payload={"valid": True},
                output_payload={"final_response_allowed": True},
            )

            tamper_audit_log_for_demo(
                source_path=source_path,
                target_path=tampered_path,
                event_index=0,
                field="action",
                value="tampered_submit_request",
            )

            result = verify_audit_chain(tampered_path)

            self.assertFalse(result["valid"])
            self.assertEqual(result["reason"], "event_hash_mismatch")
            self.assertEqual(result["failed_event_index"], 0)

    def test_chain_break_fails_verification(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "audit.jsonl"
            logger = AuditLogger(path)

            logger.append(
                stage="stage_one",
                actor="actor",
                action="action_one",
                output_payload={"ok": True},
            )

            logger.append(
                stage="stage_two",
                actor="actor",
                action="action_two",
                output_payload={"ok": True},
            )

            events = logger.read_events()
            events[1]["previous_event_hash"] = "bad_previous_hash"

            from fire_agent_demo.security.audit_log import write_jsonl

            write_jsonl(path, events)

            result = verify_audit_chain(path)

            self.assertFalse(result["valid"])
            self.assertEqual(result["reason"], "previous_event_hash_mismatch")
            self.assertEqual(result["failed_event_index"], 1)


if __name__ == "__main__":
    unittest.main()