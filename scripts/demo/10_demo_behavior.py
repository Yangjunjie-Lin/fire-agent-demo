from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.behavior import run_behavior_demo


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run the online demo pipeline: parse incident input, "
            "route query, and assess risk."
        )
    )
    parser.add_argument(
        "query",
        nargs="?",
        default=(
            "购物中心A三楼电气间起火，现场浓烟较大，"
            "疑似有人被困，东侧疏散通道被杂物堵塞。"
        ),
    )
    args = parser.parse_args()

    result = run_behavior_demo(args.query)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
