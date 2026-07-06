from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parents[2] / "src"
for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from _core_pipeline import DEFAULT_SCENARIO, dump_json
from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.agent.supervisor import run_safe_router


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SAFE-Router / Safety-Aware Fire Emergency Router.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    args = parser.parse_args()
    behavior = run_behavior_demo(args.scenario)
    dump_json(run_safe_router(args.scenario, behavior))


if __name__ == "__main__":
    main()
