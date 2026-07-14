from __future__ import annotations

import argparse
import sys
from pathlib import Path


SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.pipeline import DEFAULT_SCENARIO, dump_json
from fire_agent_demo.agent.behavior import run_behavior_demo
from fire_agent_demo.safe_router import run_safe_router, run_semantic_adapter


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SAFE-Router / Safety-Aware Fire Emergency Router.")
    parser.add_argument("--scenario", default=DEFAULT_SCENARIO)
    parser.add_argument("--input-llm-mode", choices=("off", "mock", "api"), default="off")
    args = parser.parse_args()
    semantic_adapter = run_semantic_adapter(
        args.scenario,
        enabled=args.input_llm_mode != "off",
        use_ai=args.input_llm_mode == "api",
        input_llm_mode=args.input_llm_mode,
    )
    router_input = str(semantic_adapter.get("normalized_scenario") or args.scenario)
    behavior = run_behavior_demo(router_input)
    dump_json(run_safe_router(router_input, behavior, semantic_adapter_payload=semantic_adapter))


if __name__ == "__main__":
    main()
