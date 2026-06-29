from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


try:
    from fire_agent_demo.agent.behavior import run_behavior_demo  # noqa: E402
except ImportError:
    from fire_agent_demo.behavior import run_behavior_demo  # noqa: E402

from fire_agent_demo.agent.brain import run_agent_brain  # noqa: E402
from fire_agent_demo.agent.brain_router import run_agent_brain_with_mode  # noqa: E402
from fire_agent_demo.agent.safety_checker import run_safety_checker  # noqa: E402
from fire_agent_demo.agent.secure_orchestrator import DEFAULT_SCENARIO  # noqa: E402


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def safe_json(data: Any) -> str:
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=str,
    )


def count_items(data: dict[str, Any], key: str) -> int:
    value = data.get(key)

    if isinstance(value, list):
        return len(value)

    return 0


def print_brain_summary(title: str, brain: dict[str, Any]) -> None:
    print(f"\n=== {title} ===\n")
    print(f"stage: {brain.get('stage')}")
    print(f"mode: {brain.get('mode')}")
    print(f"llm_status: {brain.get('llm_status')}")
    print(f"fallback_used: {brain.get('fallback_used')}")
    print(f"llm_error_reason: {brain.get('llm_error_reason')}")
    print(f"candidate_action_count: {count_items(brain, 'candidate_actions')}")
    print(f"blocked_action_count: {count_items(brain, 'blocked_actions')}")
    print(f"missing_confirmation_count: {count_items(brain, 'missing_confirmations')}")
    print(f"requires_human_confirmation: {brain.get('requires_human_confirmation')}")


def print_safety_summary(title: str, safety_result: dict[str, Any]) -> None:
    print(f"\n=== {title} ===\n")
    print(f"status: {safety_result.get('status')}")
    print(f"requires_human_confirmation: {safety_result.get('requires_human_confirmation')}")
    print("summary:")
    print(safe_json(safety_result.get("summary", {})))


def check_schema_preserved(
    baseline_brain: dict[str, Any],
    llm_brain: dict[str, Any],
) -> dict[str, Any]:
    baseline_candidate_ids = [
        item.get("action_id")
        for item in baseline_brain.get("candidate_actions", [])
        if isinstance(item, dict)
    ]
    llm_candidate_ids = [
        item.get("action_id")
        for item in llm_brain.get("candidate_actions", [])
        if isinstance(item, dict)
    ]

    baseline_blocked_ids = [
        item.get("blocked_action_id")
        for item in baseline_brain.get("blocked_actions", [])
        if isinstance(item, dict)
    ]
    llm_blocked_ids = [
        item.get("blocked_action_id")
        for item in llm_brain.get("blocked_actions", [])
        if isinstance(item, dict)
    ]

    baseline_confirmation_ids = [
        item.get("confirmation_id")
        for item in baseline_brain.get("missing_confirmations", [])
        if isinstance(item, dict)
    ]
    llm_confirmation_ids = [
        item.get("confirmation_id")
        for item in llm_brain.get("missing_confirmations", [])
        if isinstance(item, dict)
    ]

    return {
        "candidate_actions_preserved": baseline_candidate_ids == llm_candidate_ids,
        "blocked_actions_preserved": baseline_blocked_ids == llm_blocked_ids,
        "missing_confirmations_preserved": (
            baseline_confirmation_ids == llm_confirmation_ids
        ),
        "baseline_candidate_action_ids": baseline_candidate_ids,
        "llm_candidate_action_ids": llm_candidate_ids,
        "baseline_blocked_action_ids": baseline_blocked_ids,
        "llm_blocked_action_ids": llm_blocked_ids,
        "baseline_confirmation_ids": baseline_confirmation_ids,
        "llm_confirmation_ids": llm_confirmation_ids,
    }


def main() -> None:
    _configure_utf8_stdout()

    scenario = DEFAULT_SCENARIO

    print("\n=== Scenario ===\n")
    print(scenario)

    behavior_payload = run_behavior_demo(scenario)

    baseline_brain = run_agent_brain(behavior_payload)
    print_brain_summary("Rule-based Agent Brain v1", baseline_brain)

    baseline_safety = run_safety_checker(baseline_brain)
    print_safety_summary("Safety Checker after Rule-based Brain", baseline_safety)

    llm_brain = run_agent_brain_with_mode(
        behavior_payload,
        mode="hybrid_llm",
        enable_llm=True,
    )
    print_brain_summary("Hybrid LLM Agent Brain v2", llm_brain)

    print("\n=== LLM Analysis ===\n")
    print(safe_json(llm_brain.get("llm_analysis", {})))

    llm_safety = run_safety_checker(llm_brain)
    print_safety_summary("Safety Checker after Hybrid LLM Brain", llm_safety)

    print("\n=== Schema Preservation Check ===\n")
    print(safe_json(check_schema_preserved(baseline_brain, llm_brain)))


if __name__ == "__main__":
    main()