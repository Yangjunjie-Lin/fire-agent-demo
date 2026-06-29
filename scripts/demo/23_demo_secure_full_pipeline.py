from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


REPO_ROOT = Path(__file__).resolve().parents[2]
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


DEFAULT_AUDIT_PATH = (
    REPO_ROOT / "data" / "processed" / "audit" / "secure_pipeline_demo.jsonl"
)

DEFAULT_KEY_DIR = REPO_ROOT / ".demo_keys"


def reset_file(path: Path) -> None:
    if path.exists():
        path.unlink()


def build_display_text(output: dict) -> str:
    request_verification = output.get("request_verification", {})
    response_verification = output.get("operator_response_verification", {})
    audit_result = output.get("audit") or {}
    key_management = output.get("key_management", {})

    agent_pipeline = output.get("agent_pipeline", {})
    behavior = agent_pipeline.get("behavior", {})
    tool_results = behavior.get("tool_results", {})
    agent_brain = agent_pipeline.get("agent_brain", {})
    final_response = agent_pipeline.get("final_response_composer", {})
    hitl = agent_pipeline.get("human_in_the_loop", {})
    safety = agent_pipeline.get("safety_checker", {})

    lines: list[str] = []

    lines.append("Secure Full Pipeline Demo v1")
    lines.append("=" * 36)
    lines.append("")
    lines.append("0. Key Management")
    lines.append(f"- key_source: {key_management.get('key_source', 'in_memory_generated_keys')}")
    lines.append(f"- use_demo_keys: {key_management.get('use_demo_keys', False)}")
    if key_management.get("key_dir"):
        lines.append(f"- key_dir: {key_management.get('key_dir')}")

    lines.append("")
    lines.append("1. Crypto Auth request gate")
    lines.append(f"- request_valid: {request_verification.get('valid')}")
    lines.append(f"- decrypted: {request_verification.get('decrypted')}")
    lines.append(f"- signature_valid: {request_verification.get('signature_valid')}")
    lines.append(f"- reason: {request_verification.get('reason')}")
    lines.append(f"- sender_id: {request_verification.get('sender_id')}")
    lines.append(f"- recipient_id: {request_verification.get('recipient_id')}")

    lines.append("")
    lines.append("2. Agent safety pipeline")
    lines.append(f"- dynamic_state_backend: {tool_results.get('dynamic_state_backend')}")
    lines.append(f"- dynamic_state_source: {tool_results.get('state_source')}")
    lines.append(f"- tool_mode: {tool_results.get('tool_mode')}")
    lines.append(f"- agent_brain_stage: {agent_brain.get('stage')}")
    lines.append(f"- agent_brain_mode: {agent_brain.get('mode')}")
    lines.append(f"- agent_brain_llm_status: {agent_brain.get('llm_status')}")
    lines.append(f"- agent_brain_fallback_used: {agent_brain.get('fallback_used')}")
    lines.append(f"- safety_status: {safety.get('status')}")
    lines.append(f"- hitl_status: {hitl.get('status')}")
    lines.append(f"- final_status: {final_response.get('final_status')}")
    lines.append(
        f"- final_response_allowed: {final_response.get('final_response_allowed')}"
    )
    lines.append(
        f"- real_world_execution_allowed: "
        f"{final_response.get('real_world_execution_allowed')}"
    )

    lines.append("")
    lines.append("3. Crypto Auth response gate")
    lines.append(f"- response_valid: {response_verification.get('valid')}")
    lines.append(f"- decrypted: {response_verification.get('decrypted')}")
    lines.append(f"- signature_valid: {response_verification.get('signature_valid')}")
    lines.append(f"- reason: {response_verification.get('reason')}")
    lines.append(f"- sender_id: {response_verification.get('sender_id')}")
    lines.append(f"- recipient_id: {response_verification.get('recipient_id')}")

    lines.append("")
    lines.append("4. Audit chain")
    lines.append(f"- audit_path: {output.get('audit_path')}")
    lines.append(f"- audit_valid: {audit_result.get('valid')}")
    lines.append(f"- reason: {audit_result.get('reason')}")
    lines.append(f"- event_count: {audit_result.get('event_count')}")
    lines.append(f"- last_event_hash: {audit_result.get('last_event_hash')}")

    lines.append("")
    lines.append("Meaning:")
    lines.append("- Operator request is signed and encrypted before entering the system.")
    lines.append("- System decrypts and verifies the request before running the agent.")
    lines.append("- Agent output still passes Safety Checker and Human-in-the-loop.")
    lines.append("- System response is signed and encrypted before returning to operator.")
    lines.append("- Audit Layer records hash-chain events across the secure pipeline.")

    lines.append("")
    lines.append("Final response preview:")
    display_text = final_response.get("display_text")
    if display_text:
        lines.append("-" * 36)
        lines.append(display_text)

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
    parser.add_argument(
        "--approve-all",
        action="store_true",
        help="Simulate approving all human confirmation tasks.",
    )
    parser.add_argument(
        "--reject",
        action="append",
        default=[],
        help="Reject one confirmation id, e.g. --reject CONFIRM_POWER_ISOLATION",
    )
    parser.add_argument(
        "--keep-existing-audit",
        action="store_true",
        help="Append to existing audit log instead of resetting demo file.",
    )
    
    parser.add_argument(
        "--use-demo-keys",
        action="store_true",
        help="Use persisted demo keys from .demo_keys instead of generating keys in memory.",
    )
    parser.add_argument(
        "--init-demo-keys",
        action="store_true",
        help="Create .demo_keys if missing before running the secure pipeline.",
    )
    parser.add_argument(
        "--key-dir",
        default=str(DEFAULT_KEY_DIR),
        help="Directory for persisted demo keys. Defaults to .demo_keys.",
    )
    parser.add_argument(
        "--agent-brain-mode",
        choices=["rule_based", "hybrid_llm"],
        default="rule_based",
        help="Agent Brain mode for the secure pipeline.",
    )
    parser.add_argument(
        "--disable-llm-agent-brain",
        action="store_true",
        help="Disable the LLM call when --agent-brain-mode hybrid_llm is selected.",
    )
    parser.add_argument(
        "--dynamic-state-backend",
        choices=["mock", "sqlite"],
        default="mock",
        help="Dynamic state backend for 4C tools.",
    )
    parser.add_argument(
        "--dynamic-state-db-path",
        default=None,
        help="SQLite dynamic state DB path when --dynamic-state-backend sqlite is used.",
    )

    args = parser.parse_args()

    scenario = " ".join(args.scenario).strip() or DEFAULT_SCENARIO

    if not args.keep_existing_audit:
        reset_file(DEFAULT_AUDIT_PATH)

    operator_keys = None
    system_keys = None
    key_dir = Path(args.key_dir)

    if args.init_demo_keys:
        ensure_demo_key_material(
            key_dir,
            overwrite=False,
        )

    if args.use_demo_keys:
        identities = load_demo_identities(key_dir)
        operator_keys = identities["operator_demo"]
        system_keys = identities["fire_agent_system"]

    output = run_secure_full_pipeline_demo(
        scenario=scenario,
        approve_all=args.approve_all,
        reject_confirmation_ids=args.reject,
        audit_path=DEFAULT_AUDIT_PATH,
        operator_keys=operator_keys,
        system_keys=system_keys,
        agent_brain_mode=args.agent_brain_mode,
        enable_llm_agent_brain=not args.disable_llm_agent_brain,
        dynamic_state_backend=args.dynamic_state_backend,
        dynamic_state_db_path=args.dynamic_state_db_path,
    )

    output["key_management"] = {
        "use_demo_keys": args.use_demo_keys,
        "key_dir": str(key_dir) if args.use_demo_keys else None,
        "key_source": "persisted_demo_keys" if args.use_demo_keys else "in_memory_generated_keys",
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(build_display_text(output))


if __name__ == "__main__":
    main()
