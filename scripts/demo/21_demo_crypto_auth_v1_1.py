from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.security.crypto_auth import (
    create_encrypted_signed_message,
    decrypt_and_verify_message,
    generate_key_pair_pem,
    tamper_ciphertext_for_demo,
)


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


def build_display_text(output: dict) -> str:
    request_result = output["operator_to_system"]["decrypt_and_verify_result"]
    tampered_result = output["tampered_request"]["decrypt_and_verify_result"]
    response_result = output["system_to_operator"]["decrypt_and_verify_result"]

    lines: list[str] = []

    lines.append("Crypto Auth v1.1 Demo")
    lines.append("=" * 30)

    lines.append("")
    lines.append("Scope:")
    lines.append("- sign with sender private key")
    lines.append("- encrypt with recipient public key")
    lines.append("- decrypt with recipient private key")
    lines.append("- verify with sender public key")

    lines.append("")
    lines.append("Operator → System encrypted signed request:")
    lines.append(f"- valid: {request_result.get('valid')}")
    lines.append(f"- decrypted: {request_result.get('decrypted')}")
    lines.append(f"- signature_valid: {request_result.get('signature_valid')}")
    lines.append(f"- reason: {request_result.get('reason')}")
    lines.append(f"- sender_id: {request_result.get('sender_id')}")
    lines.append(f"- recipient_id: {request_result.get('recipient_id')}")
    lines.append(f"- encryption_alg: {request_result.get('encryption_alg')}")
    lines.append(f"- payload_hash: {request_result.get('payload_hash')}")

    lines.append("")
    lines.append("Tampered encrypted request check:")
    lines.append(f"- valid: {tampered_result.get('valid')}")
    lines.append(f"- decrypted: {tampered_result.get('decrypted')}")
    lines.append(f"- signature_valid: {tampered_result.get('signature_valid')}")
    lines.append(f"- reason: {tampered_result.get('reason')}")

    lines.append("")
    lines.append("System → Operator encrypted signed response:")
    lines.append(f"- valid: {response_result.get('valid')}")
    lines.append(f"- decrypted: {response_result.get('decrypted')}")
    lines.append(f"- signature_valid: {response_result.get('signature_valid')}")
    lines.append(f"- reason: {response_result.get('reason')}")
    lines.append(f"- sender_id: {response_result.get('sender_id')}")
    lines.append(f"- recipient_id: {response_result.get('recipient_id')}")
    lines.append(f"- encryption_alg: {response_result.get('encryption_alg')}")
    lines.append(f"- payload_hash: {response_result.get('payload_hash')}")

    lines.append("")
    lines.append("Meaning:")
    lines.append("- Only the intended recipient can decrypt the message.")
    lines.append("- The receiver can verify who signed the decrypted payload.")
    lines.append("- Ciphertext tampering is detected by AES-GCM authentication.")
    lines.append("- Crypto Auth v1.1 provides demo-level end-to-end encryption and authentication.")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "scenario",
        nargs="*",
        help="Fire emergency scenario text.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full JSON output.",
    )

    args = parser.parse_args()
    scenario = " ".join(args.scenario).strip() or DEFAULT_SCENARIO

    operator_keys = generate_key_pair_pem()
    system_keys = generate_key_pair_pem()

    request_payload = {
        "request_type": "fire_emergency_scenario",
        "scenario": scenario,
        "client_app": "demo_console",
        "real_world_execution_requested": False,
    }

    encrypted_operator_request = create_encrypted_signed_message(
        payload=request_payload,
        signer_id="operator_demo",
        signer_private_key_pem=operator_keys["private_key_pem"],
        recipient_id="fire_agent_system",
        recipient_public_key_pem=system_keys["public_key_pem"],
    )

    operator_request_result = decrypt_and_verify_message(
        encrypted_envelope=encrypted_operator_request,
        recipient_private_key_pem=system_keys["private_key_pem"],
        sender_public_key_pem=operator_keys["public_key_pem"],
        expected_sender_id="operator_demo",
        expected_recipient_id="fire_agent_system",
    )

    tampered_request = tamper_ciphertext_for_demo(encrypted_operator_request)

    tampered_result = decrypt_and_verify_message(
        encrypted_envelope=tampered_request,
        recipient_private_key_pem=system_keys["private_key_pem"],
        sender_public_key_pem=operator_keys["public_key_pem"],
        expected_sender_id="operator_demo",
        expected_recipient_id="fire_agent_system",
    )

    response_payload = {
        "response_type": "crypto_auth_v1_1_demo_response",
        "request_message_id": encrypted_operator_request["message_id"],
        "request_valid": operator_request_result["valid"],
        "accepted": operator_request_result["valid"],
        "next_stage": "agent_pipeline",
        "real_world_execution_allowed": False,
    }

    encrypted_system_response = create_encrypted_signed_message(
        payload=response_payload,
        signer_id="fire_agent_system",
        signer_private_key_pem=system_keys["private_key_pem"],
        recipient_id="operator_demo",
        recipient_public_key_pem=operator_keys["public_key_pem"],
    )

    system_response_result = decrypt_and_verify_message(
        encrypted_envelope=encrypted_system_response,
        recipient_private_key_pem=operator_keys["private_key_pem"],
        sender_public_key_pem=system_keys["public_key_pem"],
        expected_sender_id="fire_agent_system",
        expected_recipient_id="operator_demo",
    )

    output = {
        "stage": "crypto_auth_demo_v1_1",
        "mode": "sign_then_encrypt_hybrid_encryption",
        "key_notice": {
            "operator_key_pair": "generated in memory",
            "system_key_pair": "generated in memory",
            "private_keys": "not written to disk or printed",
        },
        "operator_to_system": {
            "encrypted_envelope": encrypted_operator_request,
            "decrypt_and_verify_result": operator_request_result,
        },
        "tampered_request": {
            "decrypt_and_verify_result": tampered_result,
        },
        "system_to_operator": {
            "encrypted_envelope": encrypted_system_response,
            "decrypt_and_verify_result": system_response_result,
        },
        "crypto_scope": {
            "v1": "signature_and_verification",
            "v1_1": "sign_then_encrypt_and_decrypt_then_verify",
            "encryption_enabled": True,
            "key_wrap_alg": "RSA-OAEP-SHA256",
            "content_encryption_alg": "A256GCM",
        },
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(build_display_text(output))


if __name__ == "__main__":
    main()