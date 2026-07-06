from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _core_pipeline import DEFAULT_SCENARIO, build_llm_briefing_result, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Run bounded LLM briefing boundary check.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    parser.add_argument("--allow-llm", action="store_true")
    args = parser.parse_args()
    dump_json(build_llm_briefing_result(args.scenario, allow_llm=args.allow_llm))


if __name__ == "__main__":
    main()
