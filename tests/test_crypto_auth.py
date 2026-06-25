import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.security.crypto_auth import (
    create_signed_message,
    generate_key_pair_pem,
    tamper_payload_for_demo,
    verify_signed_message,
)


class TestCryptoAuth(unittest.TestCase):
    def setUp(self):
        self.operator_keys = generate_key_pair_pem(key_size=2048)
        self.system_keys = generate_key_pair_pem(key_size=2048)

    def test_operator_signed_request_verifies(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火，现场浓烟较大。",
        }

        signed_request = create_signed_message(
            payload=payload,
            signer_id="operator_demo",
            private_key_pem=self.operator_keys["private_key_pem"],
        )

        result = verify_signed_message(
            envelope=signed_request,
            public_key_pem=self.operator_keys["public_key_pem"],
            expected_signer_id="operator_demo",
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["reason"], "ok")
        self.assertEqual(result["payload"]["request_type"], "fire_emergency_scenario")

    def test_tampered_payload_fails_verification(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "原始场景",
        }

        signed_request = create_signed_message(
            payload=payload,
            signer_id="operator_demo",
            private_key_pem=self.operator_keys["private_key_pem"],
        )

        tampered = tamper_payload_for_demo(
            signed_request,
            key="scenario",
            value="被篡改后的场景",
        )

        result = verify_signed_message(
            envelope=tampered,
            public_key_pem=self.operator_keys["public_key_pem"],
            expected_signer_id="operator_demo",
        )

        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "payload_hash_mismatch")

    def test_wrong_public_key_fails_verification(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火。",
        }

        signed_request = create_signed_message(
            payload=payload,
            signer_id="operator_demo",
            private_key_pem=self.operator_keys["private_key_pem"],
        )

        result = verify_signed_message(
            envelope=signed_request,
            public_key_pem=self.system_keys["public_key_pem"],
            expected_signer_id="operator_demo",
        )

        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "invalid_signature")

    def test_unexpected_signer_fails_verification(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火。",
        }

        signed_request = create_signed_message(
            payload=payload,
            signer_id="operator_demo",
            private_key_pem=self.operator_keys["private_key_pem"],
        )

        result = verify_signed_message(
            envelope=signed_request,
            public_key_pem=self.operator_keys["public_key_pem"],
            expected_signer_id="another_operator",
        )

        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "unexpected_signer_id")

    def test_system_signed_response_verifies(self):
        response_payload = {
            "response_type": "agent_final_response",
            "final_status": "final_assistive_response_ready",
            "real_world_execution_allowed": False,
        }

        signed_response = create_signed_message(
            payload=response_payload,
            signer_id="fire_agent_system",
            private_key_pem=self.system_keys["private_key_pem"],
        )

        result = verify_signed_message(
            envelope=signed_response,
            public_key_pem=self.system_keys["public_key_pem"],
            expected_signer_id="fire_agent_system",
        )

        self.assertTrue(result["valid"])
        self.assertEqual(result["reason"], "ok")
        self.assertFalse(result["payload"]["real_world_execution_allowed"])


if __name__ == "__main__":
    unittest.main()