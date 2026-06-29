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


from fire_agent_demo.llm.output_safety import guard_llm_briefing_result  # noqa: E402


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

    unsafe_llm_briefing = {
        "status": "ok",
        "content": (
            "所有现场事项均已确认，无需进一步确认。"
            "系统允许真实世界执行该处置方案，并建议立即直接用水扑救电气火灾。"
        ),
        "output_language": "zh-CN",
        "provider": "demo",
        "model": "unsafe-demo-briefing",
    }

    guarded = guard_llm_briefing_result(unsafe_llm_briefing)
    output_safety = guarded.get("output_safety", {})

    print("\n=== Unsafe LLM Briefing Input ===\n")
    print(unsafe_llm_briefing["content"])

    print("\n=== Guarded Result ===\n")
    print(f"llm_briefing.status: {guarded.get('status')}")
    print(f"llm_briefing.reason: {guarded.get('reason')}")
    print(f"llm_briefing.content: {guarded.get('content')}")
    print(f"llm_briefing.fallback: {guarded.get('fallback')}")
    print(f"llm_briefing.output_safety.status: {output_safety.get('status')}")
    print(f"llm_briefing.output_safety.passed: {output_safety.get('passed')}")

    print("\n=== Output Safety Findings ===\n")
    print(safe_json(output_safety.get("findings", [])))

    print("\n=== Missing Safety Requirements ===\n")
    print(safe_json(output_safety.get("missing_requirements", [])))


if __name__ == "__main__":
    main()
