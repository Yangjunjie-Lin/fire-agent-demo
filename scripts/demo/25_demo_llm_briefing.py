from __future__ import annotations

import json
import sys
from pathlib import Path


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


def main() -> None:
    _configure_utf8_stdout()

    result = run_secure_full_pipeline_demo(
        scenario=DEFAULT_SCENARIO,
        approve_all=True,
        reject_confirmation_ids=[],
        enable_llm_briefing=True,
    )

    pipeline = result.get("agent_pipeline", {})
    final_response = pipeline.get("final_response_composer", {})
    llm_briefing = pipeline.get("llm_briefing", {})

    print("\n=== Deterministic Final Response ===\n")
    print(final_response.get("display_text"))

    print("\n=== LLM-assisted Briefing ===\n")
    status = llm_briefing.get("status")
    print(f"LLM status: {status}")

    reason = llm_briefing.get("reason")
    if reason:
        print(f"reason: {reason}")

    if llm_briefing.get("status") == "ok":
        print(llm_briefing.get("content"))
    else:
        print(json.dumps(llm_briefing, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
