from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


from fire_agent_demo.agent.secure_orchestrator import (  # noqa: E402
    DEFAULT_SCENARIO,
    run_secure_full_pipeline_demo,
)


def _configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def safe_json(data: Any) -> str:
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=str,
    )


def main() -> None:
    _configure_utf8_stdout()

    result = run_secure_full_pipeline_demo(
        scenario=DEFAULT_SCENARIO,
        approve_all=True,
        enable_llm_briefing=True,
        llm_briefing_output_language="zh-CN",
        agent_brain_mode="hybrid_llm",
        enable_llm_agent_brain=True,
    )

    agent_pipeline = result.get("agent_pipeline", {})
    agent_brain = agent_pipeline.get("agent_brain", {})
    safety_checker = agent_pipeline.get("safety_checker", {})
    final_response = agent_pipeline.get("final_response_composer", {})
    llm_briefing = agent_pipeline.get("llm_briefing", {})

    print("\n=== Secure Pipeline with Hybrid LLM Agent Brain ===\n")
    print(f"agent_pipeline.agent_brain.stage: {agent_brain.get('stage')}")
    print(f"agent_pipeline.agent_brain.mode: {agent_brain.get('mode')}")
    print(f"agent_pipeline.agent_brain.llm_status: {agent_brain.get('llm_status')}")
    print(
        "agent_pipeline.agent_brain.fallback_used: "
        f"{agent_brain.get('fallback_used')}"
    )
    print(
        "agent_pipeline.agent_brain.llm_error_reason: "
        f"{agent_brain.get('llm_error_reason')}"
    )
    print(f"agent_pipeline.safety_checker.status: {safety_checker.get('status')}")
    print(
        "agent_pipeline.final_response_composer.final_status: "
        f"{final_response.get('final_status')}"
    )
    print(f"agent_pipeline.llm_briefing.status: {llm_briefing.get('status')}")
    print(
        "agent_pipeline.final_response_composer.real_world_execution_allowed: "
        f"{final_response.get('real_world_execution_allowed')}"
    )

    print("\n=== LLM Agent Brain Analysis Preview ===\n")
    print(safe_json(agent_brain.get("llm_analysis", {})))

    if llm_briefing.get("status") != "ok":
        print("\n=== LLM Briefing Fallback Details ===\n")
        print(
            safe_json(
                {
                    "status": llm_briefing.get("status"),
                    "reason": llm_briefing.get("reason"),
                    "fallback": llm_briefing.get("fallback"),
                }
            )
        )


if __name__ == "__main__":
    main()
