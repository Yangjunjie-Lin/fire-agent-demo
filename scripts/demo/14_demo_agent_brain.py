from __future__ import annotations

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


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


def main() -> None:
    scenario = " ".join(sys.argv[1:]).strip() or DEFAULT_SCENARIO

    behavior_payload = run_behavior_demo(scenario)
    agent_brain_result = run_agent_brain(behavior_payload)

    output = {
        "input": scenario,
        "agent_brain": agent_brain_result,
    }

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()