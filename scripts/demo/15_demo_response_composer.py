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


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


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
        help="Print full JSON output instead of display text.",
    )

    args = parser.parse_args()

    scenario = " ".join(args.scenario).strip() or DEFAULT_SCENARIO

    behavior_payload = run_behavior_demo(scenario)
    agent_brain_result = run_agent_brain(behavior_payload)
    response = compose_response(agent_brain_result, input_text=scenario)

    if args.json:
        print(json.dumps(response, ensure_ascii=False, indent=2))
        return

    print(response["display_text"])


if __name__ == "__main__":
    main()