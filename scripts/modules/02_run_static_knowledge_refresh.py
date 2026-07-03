from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _run_common import build_static_knowledge_refresh_result, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the controlled static knowledge refresh path.")
    parser.add_argument(
        "--mode",
        choices=("preview", "controlled_run", "confirmed_write"),
        default="controlled_run",
    )
    args = parser.parse_args()
    dump_json(build_static_knowledge_refresh_result(args.mode))


if __name__ == "__main__":
    main()

