import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.security.crypto_auth import (
    create_encrypted_signed_message,
    decrypt_and_verify_message,
)
from fire_agent_demo.security.key_manager import (
    DEFAULT_IDENTITIES,
    ensure_demo_key_material,
    load_demo_identities,
    load_public_key_registry,
    private_key_path,
    public_key_path,
    registry_path,
)


class TestKeyManager(unittest.TestCase):
    def test_ensure_demo_key_material_creates_keys_and_registry(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            result = ensure_demo_key_material(
                tmpdir,
                key_size=2048,
                overwrite=True,
            )

            self.assertEqual(result["stage"], "key_manager_v1")
            self.assertTrue(Path(result["public_key_registry_path"]).exists())

            for identity_id in DEFAULT_IDENTITIES:
                self.assertTrue(private_key_path(tmpdir, identity_id).exists())
                self.assertTrue(public_key_path(tmpdir, identity_id).exists())

            registry = result["public_key_registry"]
            self.assertFalse(registry["private_keys_included"])
            self.assertIn("operator_demo", registry["identities"])
            self.assertIn("fire_agent_system", registry["identities"])
            self.assertNotIn("private_key_pem", str(registry))

    def test_load_demo_identities_can_be_used_for_crypto_auth(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ensure_demo_key_material(
                tmpdir,
                key_size=2048,
                overwrite=True,
            )

            identities = load_demo_identities(tmpdir)
            registry = load_public_key_registry(tmpdir)

            operator = identities["operator_demo"]
            system = identities["fire_agent_system"]

            payload = {
                "request_type": "fire_emergency_scenario",
                "scenario": "购物中心A三楼电气间起火。",
                "real_world_execution_requested": False,
            }

            encrypted_request = create_encrypted_signed_message(
                payload=payload,
                signer_id="operator_demo",
                signer_private_key_pem=operator["private_key_pem"],
                recipient_id="fire_agent_system",
                recipient_public_key_pem=registry["identities"][
                    "fire_agent_system"
                ]["public_key_pem"],
            )

            result = decrypt_and_verify_message(
                encrypted_envelope=encrypted_request,
                recipient_private_key_pem=system["private_key_pem"],
                sender_public_key_pem=registry["identities"]["operator_demo"][
                    "public_key_pem"
                ],
                expected_sender_id="operator_demo",
                expected_recipient_id="fire_agent_system",
            )

            self.assertTrue(result["valid"])
            self.assertTrue(result["decrypted"])
            self.assertTrue(result["signature_valid"])
            self.assertEqual(result["reason"], "ok")

    def test_existing_keys_are_reused_when_overwrite_false(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            first = ensure_demo_key_material(
                tmpdir,
                key_size=2048,
                overwrite=True,
            )
            second = ensure_demo_key_material(
                tmpdir,
                key_size=2048,
                overwrite=False,
            )

            first_operator_fp = first["public_key_registry"]["identities"][
                "operator_demo"
            ]["public_key_fingerprint"]
            second_operator_fp = second["public_key_registry"]["identities"][
                "operator_demo"
            ]["public_key_fingerprint"]

            self.assertEqual(first_operator_fp, second_operator_fp)

    def test_registry_file_exists(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ensure_demo_key_material(
                tmpdir,
                key_size=2048,
                overwrite=True,
            )

            self.assertTrue(registry_path(tmpdir).exists())

            registry = load_public_key_registry(tmpdir)

            self.assertEqual(registry["registry_version"], "key_manager_v1")
            self.assertFalse(registry["private_keys_included"])


if __name__ == "__main__":
    unittest.main()