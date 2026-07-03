from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import DEFAULT_SCENARIO, build_online_result_summary, dump_json, load_admin_module


def main() -> None:
    parser = argparse.ArgumentParser(description="Safe online incident flow smoke test.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    args = parser.parse_args()

    module = load_admin_module()
    result = module.run_integrated_for_admin(args.scenario)
    dump_json(build_online_result_summary(result))


if __name__ == "__main__":
    main()

