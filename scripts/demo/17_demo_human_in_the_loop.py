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


def build_display_text(hitl_result: dict[str, Any]) -> str:
    summary = hitl_result.get("summary", {})
    if not isinstance(summary, dict):
        summary = {}

    lines: list[str] = []
    lines.append("Human-in-the-loop v1 人工确认门控")
    lines.append("=" * 38)
    lines.append(f"- status: {hitl_result.get('status')}")
    lines.append(
        f"- confirmation tasks: {summary.get('confirmation_task_count')}"
    )
    lines.append(f"- approved: {summary.get('approved_count')}")
    lines.append(f"- rejected: {summary.get('rejected_count')}")
    lines.append(f"- pending: {summary.get('pending_count')}")
    lines.append(
        f"- blocked action acknowledgements: "
        f"{summary.get('blocked_action_acknowledgement_count')}"
    )
    lines.append(f"- next stage: {hitl_result.get('next_stage')}")

    operator_decision = hitl_result.get("operator_decision", {})
    if isinstance(operator_decision, dict):
        lines.append("")
        lines.append("Operator decision gate:")
        lines.append(
            f"- final_response_allowed: "
            f"{operator_decision.get('final_response_allowed')}"
        )
        lines.append(
            f"- real_world_execution_allowed: "
            f"{operator_decision.get('real_world_execution_allowed')}"
        )

    confirmation_tasks = hitl_result.get("confirmation_tasks", [])
    if isinstance(confirmation_tasks, list) and confirmation_tasks:
        lines.append("")
        lines.append("Confirmation tasks:")
        for index, task in enumerate(confirmation_tasks, start=1):
            if not isinstance(task, dict):
                continue

            lines.append(
                f"{index}. [{task.get('status')}] "
                f"{task.get('priority')} | {task.get('confirmation_id')}"
            )
            lines.append(f"   question: {task.get('question')}")

            if task.get("operator_note"):
                lines.append(f"   note: {task.get('operator_note')}")

    acknowledgements = hitl_result.get("blocked_action_acknowledgements", [])
    if isinstance(acknowledgements, list) and acknowledgements:
        lines.append("")
        lines.append("Blocked actions enforced:")
        for index, item in enumerate(acknowledgements, start=1):
            if not isinstance(item, dict):
                continue

            lines.append(
                f"{index}. [{item.get('severity')}] "
                f"{item.get('blocked_action_id')}"
            )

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
        help="Simulate approving all required confirmations.",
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

    output = {
        "input": scenario,
        "response_composer": response,
        "safety_checker": safety_result,
        "human_in_the_loop": hitl_result,
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(response["display_text"])
    print()
    print("Safety Checker status:", safety_result.get("status"))
    print("Safety Checker next_stage:", safety_result.get("next_stage"))
    print()
    print(build_display_text(hitl_result))


if __name__ == "__main__":
    main()