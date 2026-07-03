from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _run_common import DEFAULT_SCENARIO, build_dynamic_state_result, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Run dynamic incident state logic.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    args = parser.parse_args()
    dump_json(build_dynamic_state_result(args.scenario))


if __name__ == "__main__":
    main()

