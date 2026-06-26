from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.security.audit_log import (
    AuditLogger,
    tamper_audit_log_for_demo,
    verify_audit_chain,
)


DEFAULT_AUDIT_PATH = REPO_ROOT / "data" / "processed" / "audit" / "audit_demo.jsonl"
DEFAULT_TAMPERED_AUDIT_PATH = (
    REPO_ROOT / "data" / "processed" / "audit" / "audit_demo_tampered.jsonl"
)


def reset_file(path: Path) -> None:
    if path.exists():
        path.unlink()


def build_display_text(output: dict) -> str:
    verify_result = output["verify_result"]
    tampered_verify_result = output["tampered_verify_result"]

    lines: list[str] = []

    lines.append("Audit Layer v1 Demo")
    lines.append("=" * 28)

    lines.append("")
    lines.append("Audit log:")
    lines.append(f"- path: {output['audit_path']}")
    lines.append(f"- event_count: {verify_result.get('event_count')}")
    lines.append(f"- chain_valid: {verify_result.get('valid')}")
    lines.append(f"- reason: {verify_result.get('reason')}")
    lines.append(f"- last_event_hash: {verify_result.get('last_event_hash')}")

    lines.append("")
    lines.append("Recorded stages:")
    for event in output["events"]:
        lines.append(
            f"- {event['stage']} | actor={event['actor']} | "
            f"action={event['action']} | event_hash={event['event_hash'][:12]}..."
        )

    lines.append("")
    lines.append("Tamper check:")
    lines.append(f"- tampered_path: {output['tampered_audit_path']}")
    lines.append(f"- chain_valid_after_tamper: {tampered_verify_result.get('valid')}")
    lines.append(f"- reason: {tampered_verify_result.get('reason')}")
    lines.append(f"- failed_event_index: {tampered_verify_result.get('failed_event_index')}")
    lines.append(f"- failed_event_id: {tampered_verify_result.get('failed_event_id')}")

    lines.append("")
    lines.append("Meaning:")
    lines.append("- Each stage records input_hash and output_hash.")
    lines.append("- Each event_hash commits to the event metadata and payload hashes.")
    lines.append("- Each event includes previous_event_hash, forming a hash chain.")
    lines.append("- If one event is modified, chain verification fails.")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print full JSON output.",
    )
    parser.add_argument(
        "--keep-existing",
        action="store_true",
        help="Append to existing audit log instead of resetting demo file.",
    )

    args = parser.parse_args()

    if not args.keep_existing:
        reset_file(DEFAULT_AUDIT_PATH)
        reset_file(DEFAULT_TAMPERED_AUDIT_PATH)

    logger = AuditLogger(DEFAULT_AUDIT_PATH)

    crypto_event = logger.append(
        stage="crypto_auth",
        actor="operator_demo",
        action="submit_encrypted_signed_request",
        input_payload={
            "request_type": "fire_emergency_scenario",
            "encrypted": True,
            "signed": True,
        },
        output_payload={
            "valid": True,
            "decrypted": True,
            "signature_valid": True,
        },
        metadata={
            "encryption_alg": "RSA-OAEP-SHA256+A256GCM",
            "signature_alg": "RSA-PSS-SHA256",
        },
    )

    parser_event = logger.append(
        stage="scenario_parser",
        actor="fire_agent_system",
        action="parse_incident",
        input_payload={
            "request_event_hash": crypto_event["event_hash"],
            "scenario": "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，东侧疏散通道被杂物堵塞。",
        },
        output_payload={
            "fire_type": "electrical_fire",
            "smoke_level": "high",
            "possible_trapped_people": True,
            "has_blocked_route": True,
            "risk_level": "high",
        },
    )

    brain_event = logger.append(
        stage="agent_brain",
        actor="fire_agent_system",
        action="generate_candidate_actions",
        input_payload={
            "previous_stage_event_hash": parser_event["event_hash"],
            "risk_level": "high",
        },
        output_payload={
            "candidate_action_count": 6,
            "blocked_action_count": 4,
            "required_confirmation_count": 7,
        },
    )

    safety_event = logger.append(
        stage="safety_checker",
        actor="fire_agent_system",
        action="validate_candidate_actions",
        input_payload={
            "previous_stage_event_hash": brain_event["event_hash"],
            "candidate_action_count": 6,
        },
        output_payload={
            "status": "pass_with_human_confirmation",
            "requires_human_confirmation": True,
        },
    )

    hitl_event = logger.append(
        stage="human_in_the_loop",
        actor="demo_operator",
        action="approve_required_confirmations",
        input_payload={
            "previous_stage_event_hash": safety_event["event_hash"],
            "required_confirmation_count": 7,
        },
        output_payload={
            "status": "human_confirmed",
            "approved_count": 7,
            "rejected_count": 0,
            "pending_count": 0,
        },
    )

    logger.append(
        stage="final_response_composer",
        actor="fire_agent_system",
        action="compose_final_assistive_response",
        input_payload={
            "previous_stage_event_hash": hitl_event["event_hash"],
            "human_status": "human_confirmed",
        },
        output_payload={
            "final_status": "final_assistive_response_ready",
            "final_response_allowed": True,
            "real_world_execution_allowed": False,
        },
    )

    verify_result = logger.verify()
    events = logger.read_events()

    tamper_audit_log_for_demo(
        source_path=DEFAULT_AUDIT_PATH,
        target_path=DEFAULT_TAMPERED_AUDIT_PATH,
        event_index=2,
        field="action",
        value="tampered_generate_actions",
    )

    tampered_verify_result = verify_audit_chain(DEFAULT_TAMPERED_AUDIT_PATH)

    output = {
        "stage": "audit_layer_demo_v1",
        "mode": "hash_chain_audit_log",
        "audit_path": str(DEFAULT_AUDIT_PATH),
        "tampered_audit_path": str(DEFAULT_TAMPERED_AUDIT_PATH),
        "verify_result": verify_result,
        "tampered_verify_result": tampered_verify_result,
        "events": events,
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(build_display_text(output))


if __name__ == "__main__":
    main()