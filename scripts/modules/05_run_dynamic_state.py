from __future__ import annotations

import argparse
import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.runtime.pipeline import DEFAULT_SCENARIO, build_dynamic_state_result, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Run dynamic state logic.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    args = parser.parse_args()
    dump_json(build_dynamic_state_result(args.scenario))


if __name__ == "__main__":
    main()
