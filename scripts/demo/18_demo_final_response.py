from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


try:
    from fire_agent_demo.agent.behavior import run_behavior_demo
except ImportError:
    from fire_agent_demo.behavior import run_behavior_demo

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.agent.response_composer import compose_response
from fire_agent_demo.agent.safety_checker import run_safety_checker
from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop
from fire_agent_demo.agent.final_response_composer import compose_final_response


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


def build_approve_all_responses(safety_result: dict[str, Any]) -> dict[str, Any]:
    responses: dict[str, Any] = {}

    for item in safety_result.get("required_confirmations", []):
        if not isinstance(item, dict):
            continue

        confirmation_id = item.get("confirmation_id")
        if confirmation_id:
            responses[str(confirmation_id)] = {
                "status": "approved",
                "operator": "demo_operator",
                "note": "Approved in demo mode.",
            }

    return responses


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
        help="Simulate approving all required human confirmations.",
    )
    parser.add_argument(
        "--reject",
        action="append",
        default=[],
        help="Reject one confirmation id, e.g. --reject CONFIRM_POWER_ISOLATION",
    )

    args = parser.parse_args()

    scenario = " ".join(args.scenario).strip() or DEFAULT_SCENARIO

    behavior_payload = run_behavior_demo(scenario)
    agent_brain_result = run_agent_brain(behavior_payload)
    response = compose_response(agent_brain_result, input_text=scenario)
    safety_result = run_safety_checker(agent_brain_result)

    human_responses: dict[str, Any] = {}

    if args.approve_all:
        human_responses.update(build_approve_all_responses(safety_result))

    for confirmation_id in args.reject:
        human_responses[confirmation_id] = {
            "status": "rejected",
            "operator": "demo_operator",
            "note": "Rejected in demo mode.",
        }

    hitl_result = run_human_in_the_loop(
        safety_result,
        human_responses=human_responses,
    )

    full_payload = {
        "input": scenario,
        "agent_brain": agent_brain_result,
        "response_composer": response,
        "safety_checker": safety_result,
        "human_in_the_loop": hitl_result,
    }

    final_response = compose_final_response(
        full_payload,
        input_text=scenario,
    )

    output = {
        **full_payload,
        "final_response_composer": final_response,
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(final_response["display_text"])


if __name__ == "__main__":
    main()