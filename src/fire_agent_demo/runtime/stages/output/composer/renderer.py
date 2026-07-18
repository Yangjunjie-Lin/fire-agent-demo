"""Deterministic ID/key-driven renderer; model prose is never translated as fact."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.output.composer.identifier_formatter import identifier_for
from fire_agent_demo.runtime.stages.output.composer.template_registry import get_template


def _records(value: Any) -> list[dict[str, Any]]:
    return (
        [item for item in value if isinstance(item, dict)]
        if isinstance(value, list)
        else []
    )


def _section(lines: list[str], title: str, rows: list[str], none: str) -> None:
    lines.append(f"## {title}")
    lines.extend(rows or [f"- {none}"])


def _mapped_line(
    item: dict[str, Any],
    *,
    mapping: dict[str, str],
    identifier_key: str,
) -> str:
    identifier = str(item.get(identifier_key) or identifier_for(item) or "")
    label = mapping.get(identifier, identifier)
    return f"- [{identifier}] {label}" if identifier else f"- {label}"


def render_briefing(briefing: dict[str, Any], *, language: str = "zh-CN") -> str:
    """Legacy v1 renderer retained as a compatibility façade."""
    template = get_template(language)
    situation = briefing.get("situation_assessment")
    situation = situation if isinstance(situation, dict) else {}
    risk_level = str(situation.get("risk_level") or "unknown")
    risk_label = template["risk_levels"].get(risk_level, risk_level)
    scenario_type = str(situation.get("scenario_type") or template["none"])

    lines = [
        f"# {template['title']}",
        f"## {template['situation']}",
        f"- scenario_type: {scenario_type}",
        f"## {template['risk']}",
        f"- [{risk_level}] {risk_label}",
    ]
    _section(
        lines,
        template["actions"],
        [
            _mapped_line(
                item,
                mapping=template["action_titles"],
                identifier_key="action_id",
            )
            for item in _records(briefing.get("assistive_actions"))
        ],
        template["none"],
    )
    _section(
        lines,
        template["blocked"],
        [
            _mapped_line(
                item,
                mapping=template["blocked_titles"],
                identifier_key="blocked_action_id",
            )
            for item in _records(briefing.get("blocked_actions"))
        ],
        template["none"],
    )
    confirmation_rows = []
    for item in _records(briefing.get("pending_confirmations")):
        identifier = str(item.get("confirmation_id") or identifier_for(item) or "")
        label = template["confirmation_questions"].get(identifier, identifier)
        confirmation_rows.append(f"- [{identifier}] {label}")
    _section(
        lines,
        template["confirmations"],
        confirmation_rows,
        template["none"],
    )

    evidence = briefing.get("evidence_basis")
    references = (
        _records(evidence.get("references"))
        if isinstance(evidence, dict)
        else []
    )
    evidence_rows = []
    for item in references:
        identifier = str(item.get("source_id") or "")
        kind = str(item.get("reference_type") or "evidence_chunk")
        kind_label = template["evidence_types"].get(kind, kind)
        evidence_rows.append(f"- [{identifier}] {kind_label}")
    _section(lines, template["evidence"], evidence_rows, template["none"])

    gap_rows = []
    for item in _records(briefing.get("evidence_gaps")):
        topic = str(item.get("topic") or "")
        if topic:
            gap_rows.append(f"- [{topic}] evidence_gap")
    _section(lines, template["gaps"], gap_rows, template["none"])
    lines.extend(
        [
            f"## {template['boundary']}",
            f"- {template['real_world']}",
            "- real_world_execution_allowed: false",
        ]
    )
    return "\n".join(lines)


def render_from_plan(render_plan: dict[str, Any]) -> str:
    """Render exclusively from a validated Proof-Carrying Output Assurance render plan."""

    language = str(render_plan.get("language") or "")
    template = get_template(language)
    section_labels = template["m3_sections"]
    templates = template["m3_templates"]
    action_titles = template["action_titles"]
    confirmation_questions = template["confirmation_questions"]
    lines = [f"# {template['title']}"]
    current_section: str | None = None
    for item in render_plan.get("render_items", []):
        if not isinstance(item, dict):
            raise ValueError("render plan item must be an object")
        section = str(item.get("section") or "")
        if section not in section_labels:
            raise ValueError("unknown render section")
        if section != current_section:
            lines.append(f"## {section_labels[section]}")
            current_section = section
        key = str(item.get("template_key") or "")
        if key not in templates:
            raise ValueError("unknown render template")
        arguments = item.get("template_arguments")
        if not isinstance(arguments, dict):
            raise ValueError("template arguments must be an object")
        safe_args = {
            "risk_level": str(arguments.get("risk_level") or "unknown"),
            "release_status": str(arguments.get("release_status") or ""),
            "action_id": str(arguments.get("action_id") or ""),
            "blocked_action_id": str(arguments.get("blocked_action_id") or ""),
            "confirmation_id": str(arguments.get("confirmation_id") or ""),
        }
        safe_args["action_label"] = action_titles.get(
            safe_args["action_id"], safe_args["action_id"]
        )
        safe_args["confirmation_label"] = confirmation_questions.get(
            safe_args["confirmation_id"], safe_args["confirmation_id"]
        )
        text = templates[key].format(**safe_args)
        citations = [
            str(value)
            for value in item.get("citation_ids", [])
            if isinstance(value, str)
        ]
        if citations:
            text += " " + " ".join(f"[{citation}]" for citation in citations)
        lines.append(f"- {text}")
    return "\n".join(lines)


__all__ = ["render_briefing", "render_from_plan"]
