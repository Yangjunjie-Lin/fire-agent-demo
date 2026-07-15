"""Deterministic slot renderer for structured briefings."""

from __future__ import annotations

import json
from typing import Any

from fire_agent_demo.composition.identifier_formatter import identifier_for
from fire_agent_demo.composition.template_registry import get_template


def _records(value: Any) -> list[dict[str, Any]]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _line(item: dict[str, Any]) -> str:
    identifier = identifier_for(item)
    label = (
        item.get("title")
        or item.get("question")
        or item.get("reason")
        or item.get("rationale")
        or item.get("status")
        or ""
    )
    return f"- [{identifier}] {label}" if identifier else f"- {label}"


def _section(lines: list[str], title: str, items: list[dict[str, Any]], none: str) -> None:
    lines.append(f"## {title}")
    if items:
        lines.extend(_line(item) for item in items)
    else:
        lines.append(f"- {none}")


def render_briefing(briefing: dict[str, Any], *, language: str = "zh-CN") -> str:
    template = get_template(language)
    situation = briefing.get("situation_assessment")
    lines = [f"# {template['title']}", f"## {template['situation']}"]
    if isinstance(situation, dict) and situation:
        lines.append("```json")
        lines.append(json.dumps(situation, ensure_ascii=False, sort_keys=True))
        lines.append("```")
    else:
        lines.append(f"- {template['none']}")

    _section(
        lines,
        template["actions"],
        _records(briefing.get("assistive_actions")),
        template["none"],
    )
    _section(
        lines,
        template["blocked"],
        _records(briefing.get("blocked_actions")),
        template["none"],
    )
    _section(
        lines,
        template["confirmations"],
        _records(briefing.get("pending_confirmations")),
        template["none"],
    )
    evidence = briefing.get("evidence_basis")
    references = _records(evidence.get("references")) if isinstance(evidence, dict) else []
    _section(lines, template["evidence"], references, template["none"])
    lines.append(f"## {template['dynamic']}")
    dynamic = briefing.get("dynamic_state")
    lines.append(
        "```json\n"
        + json.dumps(dynamic if isinstance(dynamic, dict) else {}, ensure_ascii=False, sort_keys=True)
        + "\n```"
    )
    lines.extend(
        [
            f"## {template['boundary']}",
            f"- {template['real_world']}",
            "- real_world_execution_allowed: false",
        ]
    )
    return "\n".join(lines)

