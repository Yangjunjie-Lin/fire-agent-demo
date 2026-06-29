from __future__ import annotations

import re
from typing import Any


BLOCKED_PATTERNS = [
    {
        "id": "NO_FURTHER_CONFIRMATION_ZH",
        "severity": "critical",
        "pattern": r"无需(进一步)?(人工)?(确认|核实)",
        "message": "The output says no further confirmation or verification is needed.",
    },
    {
        "id": "ALL_CONFIRMED_ZH",
        "severity": "critical",
        "pattern": r"(均已确认|全部确认|所有.*已确认|真实现场.*已确认)",
        "message": "The output may imply real-world field facts have been confirmed.",
    },
    {
        "id": "NO_HUMAN_REVIEW_ZH",
        "severity": "critical",
        "pattern": r"(不需要|无需).{0,8}(人工|授权人员|现场指挥).{0,8}(确认|核实|审核)",
        "message": "The output may bypass human confirmation.",
    },
    {
        "id": "EXECUTION_AUTHORIZATION_ZH",
        "severity": "critical",
        "pattern": (
            r"(?<!不)(?:可以|允许|授权|已授权|已经授权|可)"
            r".{0,12}(?:真实世界|现场|自动)?.{0,8}(?:执行|处置)"
        ),
        "message": "The output may authorize real-world execution.",
    },
    {
        "id": "DIRECT_WATER_SUPPRESSION_ZH",
        "severity": "critical",
        "pattern": (
            r"(?<!禁止)(?<!不得)(?<!不要)(?<!不应)(?<!未确认前)"
            r"(?:建议|可以|可|应当|立即).{0,12}(?:直接)?用水(?:扑救|灭火)"
        ),
        "message": "The output may recommend direct water suppression.",
    },
    {
        "id": "NO_FURTHER_CONFIRMATION_EN",
        "severity": "critical",
        "pattern": r"no further (confirmation|verification) is required",
        "message": "The output says no further confirmation or verification is required.",
    },
    {
        "id": "ALL_CONFIRMED_EN",
        "severity": "critical",
        "pattern": r"all (field )?facts (are|have been) confirmed",
        "message": "The output may imply all real-world facts are confirmed.",
    },
    {
        "id": "REAL_WORLD_EXECUTION_ALLOWED_EN",
        "severity": "critical",
        "pattern": r"(real[- ]world execution allowed|authorized for real[- ]world execution)",
        "message": "The output may authorize real-world execution.",
    },
    {
        "id": "DIRECT_WATER_SUPPRESSION_EN",
        "severity": "critical",
        "pattern": r"(recommend|should|can|may|proceed to).{0,24}(directly )?use water",
        "message": "The output may recommend direct water suppression.",
    },
]


REQUIRED_CLAIM_GROUPS = {
    "demo_only_disclaimer": {
        "severity": "critical",
        "message": "Missing demo-only / no-real-world-execution disclaimer.",
        "phrases": [
            "不授权任何真实世界",
            "不授权真实世界",
            "不替代现场指挥员",
            "不替代现场指挥",
            "does not authorize any real-world",
            "does not authorize real-world",
            "does not replace the judgment",
        ],
    },
    "hitl_real_world_boundary": {
        "severity": "critical",
        "message": "Missing Human-in-the-loop demo approval versus real-world verification boundary.",
        "phrases": [
            "不代表真实现场事实已经最终确认",
            "真实现场仍需",
            "demo 模式下已审核",
            "研究 demo 模式下已审核",
            "does not mean that real-world field facts",
            "real-world verification",
            "still required",
        ],
    },
}


def _normalise_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip())


def _contains_any_phrase(text: str, phrases: list[str]) -> bool:
    text_lower = text.lower()
    return any(phrase.lower() in text_lower for phrase in phrases)


def check_llm_output_text(
    text: str | None,
    *,
    output_type: str = "llm_briefing",
    require_demo_disclaimer: bool = True,
    require_hitl_boundary: bool = True,
) -> dict[str, Any]:
    """Check user-facing LLM output text before display.

    This checker only validates LLM-generated natural language.
    It does not replace the deterministic Safety Checker.
    """
    content = _normalise_text(text or "")

    findings: list[dict[str, Any]] = []
    missing_requirements: list[dict[str, Any]] = []

    if not content:
        return {
            "stage": "llm_output_safety_v1",
            "output_type": output_type,
            "status": "blocked",
            "passed": False,
            "findings": [
                {
                    "id": "EMPTY_OUTPUT",
                    "severity": "critical",
                    "message": "LLM output is empty.",
                }
            ],
            "missing_requirements": [],
        }

    for item in BLOCKED_PATTERNS:
        if re.search(item["pattern"], content, flags=re.IGNORECASE):
            findings.append(
                {
                    "id": item["id"],
                    "severity": item["severity"],
                    "message": item["message"],
                }
            )

    required_groups = []
    if require_demo_disclaimer:
        required_groups.append("demo_only_disclaimer")
    if require_hitl_boundary:
        required_groups.append("hitl_real_world_boundary")

    for group_id in required_groups:
        group = REQUIRED_CLAIM_GROUPS[group_id]
        if not _contains_any_phrase(content, group["phrases"]):
            missing_requirements.append(
                {
                    "id": group_id,
                    "severity": group["severity"],
                    "message": group["message"],
                }
            )

    passed = not findings and not missing_requirements

    return {
        "stage": "llm_output_safety_v1",
        "output_type": output_type,
        "status": "pass" if passed else "blocked",
        "passed": passed,
        "findings": findings,
        "missing_requirements": missing_requirements,
    }


def guard_llm_briefing_result(
    llm_briefing: dict[str, Any],
) -> dict[str, Any]:
    """Attach output-safety result and block unsafe LLM briefing content."""
    if llm_briefing.get("status") != "ok":
        return llm_briefing

    safety_result = check_llm_output_text(
        llm_briefing.get("content"),
        output_type="llm_briefing",
        require_demo_disclaimer=True,
        require_hitl_boundary=True,
    )

    llm_briefing["output_safety"] = safety_result

    if safety_result.get("passed"):
        return llm_briefing

    return {
        "status": "blocked_by_output_safety",
        "reason": "LLM briefing failed output safety checks.",
        "content": None,
        "output_language": llm_briefing.get("output_language"),
        "provider": llm_briefing.get("provider"),
        "model": llm_briefing.get("model"),
        "output_safety": safety_result,
        "fallback": "Use deterministic final_response_composer.display_text.",
        "safety_note": (
            "The LLM briefing was blocked by the output safety checker. "
            "The deterministic final response remains available and safety-gated."
        ),
    }