import sys
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.security.crypto_auth import (
    create_encrypted_signed_message,
    decrypt_and_verify_message,
    generate_key_pair_pem,
    tamper_ciphertext_for_demo,
)


class TestCryptoAuthV11(unittest.TestCase):
    def setUp(self):
        self.operator_keys = generate_key_pair_pem(key_size=2048)
        self.system_keys = generate_key_pair_pem(key_size=2048)
        self.attacker_keys = generate_key_pair_pem(key_size=2048)

    def test_operator_encrypted_signed_request_decrypts_and_verifies(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火，现场浓烟较大。",
            "real_world_execution_requested": False,
        }

        encrypted_request = create_encrypted_signed_message(
            payload=payload,
            signer_id="operator_demo",
            signer_private_key_pem=self.operator_keys["private_key_pem"],
            recipient_id="fire_agent_system",
            recipient_public_key_pem=self.system_keys["public_key_pem"],
        )

        result = decrypt_and_verify_message(
            encrypted_envelope=encrypted_request,
            recipient_private_key_pem=self.system_keys["private_key_pem"],
            sender_public_key_pem=self.operator_keys["public_key_pem"],
            expected_sender_id="operator_demo",
            expected_recipient_id="fire_agent_system",
        )

        self.assertTrue(result["valid"])
        self.assertTrue(result["decrypted"])
        self.assertTrue(result["signature_valid"])
        self.assertEqual(result["reason"], "ok")
        self.assertEqual(result["payload"]["request_type"], "fire_emergency_scenario")
        self.assertFalse(result["payload"]["real_world_execution_requested"])

    def test_system_encrypted_signed_response_decrypts_and_verifies(self):
        payload = {
            "response_type": "agent_final_response",
            "final_status": "final_assistive_response_ready",
            "real_world_execution_allowed": False,
        }

        encrypted_response = create_encrypted_signed_message(
            payload=payload,
            signer_id="fire_agent_system",
            signer_private_key_pem=self.system_keys["private_key_pem"],
            recipient_id="operator_demo",
            recipient_public_key_pem=self.operator_keys["public_key_pem"],
        )

        result = decrypt_and_verify_message(
            encrypted_envelope=encrypted_response,
            recipient_private_key_pem=self.operator_keys["private_key_pem"],
            sender_public_key_pem=self.system_keys["public_key_pem"],
            expected_sender_id="fire_agent_system",
            expected_recipient_id="operator_demo",
        )

        self.assertTrue(result["valid"])
        self.assertTrue(result["decrypted"])
        self.assertTrue(result["signature_valid"])
        self.assertEqual(result["payload"]["response_type"], "agent_final_response")
        self.assertFalse(result["payload"]["real_world_execution_allowed"])

    def test_wrong_recipient_private_key_cannot_decrypt(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火。",
        }

        encrypted_request = create_encrypted_signed_message(
            payload=payload,
            signer_id="operator_demo",
            signer_private_key_pem=self.operator_keys["private_key_pem"],
            recipient_id="fire_agent_system",
            recipient_public_key_pem=self.system_keys["public_key_pem"],
        )

        result = decrypt_and_verify_message(
            encrypted_envelope=encrypted_request,
            recipient_private_key_pem=self.attacker_keys["private_key_pem"],
            sender_public_key_pem=self.operator_keys["public_key_pem"],
            expected_sender_id="operator_demo",
            expected_recipient_id="fire_agent_system",
        )

        self.assertFalse(result["valid"])
        self.assertFalse(result["decrypted"])
        self.assertFalse(result["signature_valid"])

    def test_tampered_ciphertext_fails_decryption(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火。",
        }

        encrypted_request = create_encrypted_signed_message(
            payload=payload,
            signer_id="operator_demo",
            signer_private_key_pem=self.operator_keys["private_key_pem"],
            recipient_id="fire_agent_system",
            recipient_public_key_pem=self.system_keys["public_key_pem"],
        )

        tampered = tamper_ciphertext_for_demo(encrypted_request)

        result = decrypt_and_verify_message(
            encrypted_envelope=tampered,
            recipient_private_key_pem=self.system_keys["private_key_pem"],
            sender_public_key_pem=self.operator_keys["public_key_pem"],
            expected_sender_id="operator_demo",
            expected_recipient_id="fire_agent_system",
        )

        self.assertFalse(result["valid"])
        self.assertFalse(result["decrypted"])
        self.assertFalse(result["signature_valid"])
        self.assertIn(
            result["reason"],
            {"invalid_authentication_tag", "decryption_error"},
        )

    def test_wrong_sender_public_key_fails_signature_verification(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火。",
        }

        encrypted_request = create_encrypted_signed_message(
            payload=payload,
            signer_id="operator_demo",
            signer_private_key_pem=self.operator_keys["private_key_pem"],
            recipient_id="fire_agent_system",
            recipient_public_key_pem=self.system_keys["public_key_pem"],
        )

        result = decrypt_and_verify_message(
            encrypted_envelope=encrypted_request,
            recipient_private_key_pem=self.system_keys["private_key_pem"],
            sender_public_key_pem=self.attacker_keys["public_key_pem"],
            expected_sender_id="operator_demo",
            expected_recipient_id="fire_agent_system",
        )

        self.assertFalse(result["valid"])
        self.assertTrue(result["decrypted"])
        self.assertFalse(result["signature_valid"])
        self.assertEqual(result["reason"], "invalid_signature")

    def test_unexpected_recipient_id_fails_before_decryption(self):
        payload = {
            "request_type": "fire_emergency_scenario",
            "scenario": "购物中心A三楼电气间起火。",
        }

        encrypted_request = create_encrypted_signed_message(
            payload=payload,
            signer_id="operator_demo",
            signer_private_key_pem=self.operator_keys["private_key_pem"],
            recipient_id="fire_agent_system",
            recipient_public_key_pem=self.system_keys["public_key_pem"],
        )

        result = decrypt_and_verify_message(
            encrypted_envelope=encrypted_request,
            recipient_private_key_pem=self.system_keys["private_key_pem"],
            sender_public_key_pem=self.operator_keys["public_key_pem"],
            expected_sender_id="operator_demo",
            expected_recipient_id="wrong_recipient",
        )

        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "unexpected_recipient_id")


if __name__ == "__main__":
    unittest.main()