from __future__ import annotations

import argparse
import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.runtime_flags import DEFAULT_SCENARIO
from fire_agent_demo.control_planes.scenario_runner.output import dump_json
from fire_agent_demo.control_planes.scenario_runner.result_views import build_rule_evidence_state_fusion_result


def main() -> None:
    parser = argparse.ArgumentParser(description="Run rule + evidence + state fusion.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    args = parser.parse_args()
    dump_json(build_rule_evidence_state_fusion_result(args.scenario))


if __name__ == "__main__":
    main()
