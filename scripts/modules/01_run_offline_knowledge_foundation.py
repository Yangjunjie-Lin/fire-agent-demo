from __future__ import annotations

import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.resource_refresh import (
    build_offline_knowledge_foundation_result,
)
from fire_agent_demo.control_planes.scenario_runner.output import dump_json


def main() -> None:
    dump_json(build_offline_knowledge_foundation_result())


if __name__ == "__main__":
    main()
