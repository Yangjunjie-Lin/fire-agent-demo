from __future__ import annotations

import argparse
import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.runtime.pipeline import (  # noqa: E402
    DEFAULT_SCENARIO,
    build_deterministic_composer_result,
    dump_json,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run deterministic bilingual briefing composition."
    )
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    parser.add_argument("--output-language", choices=("zh-CN", "en"), default="zh-CN")
    args = parser.parse_args()
    dump_json(
        build_deterministic_composer_result(
            args.scenario,
            output_language=args.output_language,
        )
    )


if __name__ == "__main__":
    main()

