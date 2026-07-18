from __future__ import annotations

import argparse
import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.runtime_flags import DEFAULT_SCENARIO
from fire_agent_demo.control_planes.scenario_runner.output import dump_json
from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.input import canonicalize_input
from fire_agent_demo.runtime.stages.routing import build_routing_plan


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SAFE-Router / Safety-Aware Fire Emergency Router.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    args = parser.parse_args()
    canonical = canonicalize_input(args.scenario)
    incident_shell = prepare_incident_shell(canonical)
    dump_json(build_routing_plan(canonical, incident_shell))


if __name__ == "__main__":
    main()
