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
    create_signed_message,
    generate_key_pair_pem,
    tamper_payload_for_demo,
    verify_signed_message,
)


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


def build_display_text(output: dict) -> str:
    lines = []

    lines.append("Crypto Auth v1 Demo")
    lines.append("=" * 28)

    lines.append("")
    lines.append("Key pairs:")
    lines.append("- operator_key_pair: generated in memory")
    lines.append("- system_key_pair: generated in memory")
    lines.append("- private keys are not written to disk")

    lines.append("")
    lines.append("Operator → System request:")
    request_verification = output["operator_request_verification"]
    lines.append(f"- request_signature_valid: {request_verification['valid']}")
    lines.append(f"- reason: {request_verification['reason']}")
    lines.append(f"- signer_id: {request_verification.get('signer_id')}")
    lines.append(f"- payload_hash: {request_verification.get('payload_hash')}")

    tampered_verification = output["tampered_request_verification"]
    lines.append("")
    lines.append("Tampered request check:")
    lines.append(f"- tampered_signature_valid: {tampered_verification['valid']}")
    lines.append(f"- reason: {tampered_verification['reason']}")

    response_verification = output["system_response_verification"]
    lines.append("")
    lines.append("System → Operator response:")
    lines.append(f"- response_signature_valid: {response_verification['valid']}")
    lines.append(f"- reason: {response_verification['reason']}")
    lines.append(f"- signer_id: {response_verification.get('signer_id')}")
    lines.append(f"- payload_hash: {response_verification.get('payload_hash')}")

    lines.append("")
    lines.append("Meaning:")
    lines.append("- Operator request can be authenticated with operator public key.")
    lines.append("- System response can be authenticated with system public key.")
    lines.append("- If payload is changed after signing, verification fails.")
    lines.append("- Crypto Auth v1 provides signing and verification, not encryption yet.")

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

    signed_operator_request = create_signed_message(
        payload=request_payload,
        signer_id="operator_demo",
        private_key_pem=operator_keys["private_key_pem"],
    )

    operator_request_verification = verify_signed_message(
        envelope=signed_operator_request,
        public_key_pem=operator_keys["public_key_pem"],
        expected_signer_id="operator_demo",
    )

    tampered_request = tamper_payload_for_demo(
        signed_operator_request,
        key="scenario",
        value="篡改后的消防场景文本",
    )

    tampered_request_verification = verify_signed_message(
        envelope=tampered_request,
        public_key_pem=operator_keys["public_key_pem"],
        expected_signer_id="operator_demo",
    )

    system_response_payload = {
        "response_type": "crypto_auth_v1_demo_response",
        "request_message_id": signed_operator_request["message_id"],
        "request_payload_hash": signed_operator_request["payload_hash"],
        "accepted": operator_request_verification["valid"],
        "next_stage": "agent_pipeline",
        "real_world_execution_allowed": False,
    }

    signed_system_response = create_signed_message(
        payload=system_response_payload,
        signer_id="fire_agent_system",
        private_key_pem=system_keys["private_key_pem"],
    )

    system_response_verification = verify_signed_message(
        envelope=signed_system_response,
        public_key_pem=system_keys["public_key_pem"],
        expected_signer_id="fire_agent_system",
    )

    output = {
        "stage": "crypto_auth_demo_v1",
        "mode": "rsa_pss_signature_verification",
        "operator_request": {
            "signed_envelope": signed_operator_request,
            "public_key_pem": operator_keys["public_key_pem"],
            "private_key_notice": "private key generated in memory and not displayed",
        },
        "operator_request_verification": operator_request_verification,
        "tampered_request_verification": tampered_request_verification,
        "system_response": {
            "signed_envelope": signed_system_response,
            "public_key_pem": system_keys["public_key_pem"],
            "private_key_notice": "private key generated in memory and not displayed",
        },
        "system_response_verification": system_response_verification,
        "crypto_scope": {
            "v1": "signature_and_verification",
            "v1_1_next": "hybrid_encryption_and_decryption",
            "encryption_enabled": False,
        },
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(build_display_text(output))


if __name__ == "__main__":
    main()