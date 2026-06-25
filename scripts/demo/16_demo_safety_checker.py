from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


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


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


def build_display_text(safety_result: dict[str, object]) -> str:
    summary = safety_result.get("summary", {})

    if not isinstance(summary, dict):
        summary = {}

    lines = []
    lines.append("Safety Checker v1 检查结果")
    lines.append("=" * 32)
    lines.append(f"- status: {safety_result.get('status')}")
    lines.append(f"- candidate actions: {summary.get('candidate_action_count')}")
    lines.append(
        f"- approved actions: {summary.get('approved_candidate_action_count')}"
    )
    lines.append(
        f"- actions requiring revision: {summary.get('actions_requiring_revision_count')}"
    )
    lines.append(f"- blocked actions enforced: {summary.get('blocked_action_count')}")
    lines.append(
        f"- required confirmations: {summary.get('required_confirmation_count')}"
    )
    lines.append(f"- safety findings: {summary.get('safety_finding_count')}")
    lines.append(f"- next stage: {safety_result.get('next_stage')}")

    findings = safety_result.get("safety_findings", [])
    if isinstance(findings, list) and findings:
        lines.append("")
        lines.append("Safety findings:")
        for index, finding in enumerate(findings, start=1):
            if not isinstance(finding, dict):
                continue

            lines.append(
                f"{index}. [{finding.get('severity')}] "
                f"{finding.get('title')} "
                f"(category: {finding.get('category')})"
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

    args = parser.parse_args()

    scenario = " ".join(args.scenario).strip() or DEFAULT_SCENARIO

    behavior_payload = run_behavior_demo(scenario)
    agent_brain_result = run_agent_brain(behavior_payload)
    response = compose_response(agent_brain_result, input_text=scenario)
    safety_result = run_safety_checker(agent_brain_result)

    output = {
        "input": scenario,
        "response_composer": response,
        "safety_checker": safety_result,
    }

    if args.json:
        print(json.dumps(output, ensure_ascii=False, indent=2))
        return

    print(response["display_text"])
    print()
    print(build_display_text(safety_result))


if __name__ == "__main__":
    main()