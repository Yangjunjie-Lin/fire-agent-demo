from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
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


DEFAULT_KEY_DIR = REPO_ROOT / ".demo_keys"


def remove_key_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)


def summarize_registry(registry: dict) -> dict:
    return {
        "registry_version": registry.get("registry_version"),
        "private_keys_included": registry.get("private_keys_included"),
        "identities": {
            identity_id: {
                "identity_id": item.get("identity_id"),
                "public_key_fingerprint": item.get("public_key_fingerprint"),
                "public_key_path": item.get("public_key_path"),
            }
            for identity_id, item in registry.get("identities", {}).items()
        },
    }


def build_display_text(output: dict) -> str:
    crypto_check = output["crypto_auth_check"]

    lines: list[str] = []

    lines.append("Key Management v1 Demo")
    lines.append("=" * 30)

    lines.append("")
    lines.append("Key directory:")
    lines.append(f"- key_dir: {output['key_dir']}")
    lines.append(f"- registry_path: {output['public_key_registry_path']}")
    lines.append("- private keys are stored locally and are not printed")

    lines.append("")
    lines.append("Identities:")
    for identity_id, info in output["identity_summary"].items():
        lines.append(f"- {identity_id}")
        lines.append(f"  - private_key_exists: {info['private_key_exists']}")
        lines.append(f"  - public_key_exists: {info['public_key_exists']}")
        lines.append(f"  - public_key_fingerprint: {info['public_key_fingerprint']}")

    lines.append("")
    lines.append("Public key registry:")
    registry_summary = output["public_key_registry_summary"]
    lines.append(
        f"- private_keys_included: {registry_summary['private_keys_included']}"
    )
    lines.append(
        f"- registered_identities: "
        f"{', '.join(registry_summary['identities'].keys())}"
    )

    lines.append("")
    lines.append("Crypto Auth check using persisted keys:")
    lines.append(f"- valid: {crypto_check.get('valid')}")
    lines.append(f"- decrypted: {crypto_check.get('decrypted')}")
    lines.append(f"- signature_valid: {crypto_check.get('signature_valid')}")
    lines.append(f"- reason: {crypto_check.get('reason')}")
    lines.append(f"- sender_id: {crypto_check.get('sender_id')}")
    lines.append(f"- recipient_id: {crypto_check.get('recipient_id')}")

    lines.append("")
    lines.append("Meaning:")
    lines.append("- Operator and System keys are no longer only generated in memory.")
    lines.append("- Private keys stay in the local .demo_keys directory.")
    lines.append("- Public keys are registered in public_key_registry.json.")
    lines.append("- The persisted keys can be used by Crypto Auth v1.1.")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full JSON output.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete and regenerate demo keys.",
    )
    parser.add_argument(
        "--key-size",
        type=int,
        default=3072,
        help="RSA key size. Use 2048 for faster tests, 3072 by default.",
    )

    args = parser.parse_args()

    if args.reset:
        remove_key_dir(DEFAULT_KEY_DIR)

    key_material = ensure_demo_key_material(
        DEFAULT_KEY_DIR,
        key_size=args.key_size,
        overwrite=False,
    )

    identities = load_demo_identities(DEFAULT_KEY_DIR)
    registry = load_public_key_registry(DEFAULT_KEY_DIR)

    operator = identities["operator_demo"]
    system = identities["fire_agent_system"]

    payload = {
        "request_type": "fire_emergency_scenario",
        "scenario": "购物中心A三楼电气间起火，现场浓烟较大。",
        "real_world_execution_requested": False,
    }

    encrypted_request = create_encrypted_signed_message(
        payload=payload,
        signer_id="operator_demo",
        signer_private_key_pem=operator["private_key_pem"],
        recipient_id="fire_agent_system",
        recipient_public_key_pem=registry["identities"]["fire_agent_system"][
            "public_key_pem"
        ],
    )

    crypto_check = decrypt_and_verify_message(
        encrypted_envelope=encrypted_request,
        recipient_private_key_pem=system["private_key_pem"],
        sender_public_key_pem=registry["identities"]["operator_demo"][
            "public_key_pem"
        ],
        expected_sender_id="operator_demo",
        expected_recipient_id="fire_agent_system",
    )

    identity_summary = {}
    for identity_id in DEFAULT_IDENTITIES:
        identity_summary[identity_id] = {
            "private_key_exists": private_key_path(
                DEFAULT_KEY_DIR,
                identity_id,
            ).exists(),
            "public_key_exists": public_key_path(
                DEFAULT_KEY_DIR,
                identity_id,
            ).exists(),
            "public_key_fingerprint": registry["identities"][identity_id][
                "public_key_fingerprint"
            ],
        }

    output = {
        "stage": "key_manager_demo_v1",
        "key_dir": str(DEFAULT_KEY_DIR),
        "public_key_registry_path": str(registry_path(DEFAULT_KEY_DIR)),
        "key_material_summary": {
            "identity_count": len(key_material["identities"]),
            "private_key_notice": key_material["private_key_notice"],
        },
        "identity_summary": identity_summary,
        "public_key_registry_summary": summarize_registry(registry),
        "crypto_auth_check": {
            key: value
            for key, value in crypto_check.items()
            if key not in {"signed_envelope", "payload"}
        },
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(build_display_text(output))


if __name__ == "__main__":
    main()