"""Deterministic render-plan construction and safe unit-level truncation."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.output.contracts.content_models import RENDER_PLAN_SCHEMA_VERSION
from fire_agent_demo.runtime.stages.output.composer.template_registry import (
    get_template_bundle_sha256,
)
from fire_agent_demo.runtime.stages.output.composer.renderer import render_from_plan


MANDATORY_CLAIM_TYPES = {
    "safety_boundary_notice",
    "confirmation_request",
    "blocked_action_notice",
    "release_status_notice",
    "evidence_gap",
}


def build_render_plan(
    *,
    visible_units: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    language: str,
    policy: dict[str, Any],
) -> dict[str, Any]:
    citation_by_unit: dict[str, list[str]] = {}
    for citation in citations:
        citation_by_unit.setdefault(str(citation["content_unit_id"]), []).append(
            str(citation["citation_id"])
        )
    ordered = sorted(visible_units, key=lambda item: item["ordering_key"])
    max_actions = int(policy["max_visible_actions"])
    max_confirmations = int(policy["max_visible_confirmations"])
    retained: list[dict[str, Any]] = []
    omitted: list[str] = []
    action_count = confirmation_count = 0
    for unit in ordered:
        if unit["claim_type"] in {"approved_action", "conditional_action"}:
            action_count += 1
            if action_count > max_actions:
                omitted.append(unit["content_unit_id"])
                continue
        if unit["claim_type"] == "confirmation_request":
            confirmation_count += 1
            if confirmation_count > max_confirmations:
                # Confirmation notices are mandatory. Exceeding the bounded
                # policy is an integrity failure rather than silent truncation.
                raise ValueError("required confirmations exceed policy bound")
        retained.append(unit)
    section_order = []
    for unit in retained:
        if unit["section"] not in section_order:
            section_order.append(unit["section"])
    render_items = [
        {
            "content_unit_id": item["content_unit_id"],
            "section": item["section"],
            "claim_type": item["claim_type"],
            "template_key": item["template_key"],
            "template_arguments": item["template_arguments"],
            "citation_ids": sorted(citation_by_unit.get(item["content_unit_id"], [])),
        }
        for item in retained
    ]
    return {
        "render_plan_schema_version": RENDER_PLAN_SCHEMA_VERSION,
        "language": language,
        "template_bundle_id": policy["template_bundle_id"],
        "template_bundle_sha256": get_template_bundle_sha256(),
        "ordered_content_unit_ids": [
            item["content_unit_id"] for item in retained
        ],
        "section_plan": [
            {
                "section": section,
                "content_unit_ids": [
                    item["content_unit_id"]
                    for item in retained
                    if item["section"] == section
                ],
            }
            for section in section_order
        ],
        "render_items": render_items,
        "required_safety_notices": [
            item["content_unit_id"]
            for item in retained
            if item["claim_type"] == "safety_boundary_notice"
        ],
        "required_confirmation_notices": [
            item["content_unit_id"]
            for item in retained
            if item["claim_type"] == "confirmation_request"
        ],
        "required_prohibition_notices": [
            item["content_unit_id"]
            for item in retained
            if item["claim_type"] == "blocked_action_notice"
        ],
        "truncation_plan": {
            "unit_level_only": True,
            "omitted_content_unit_ids": omitted,
            "mandatory_claim_types_never_truncated": sorted(MANDATORY_CLAIM_TYPES),
        },
        "rendered_text_sha256": "",
        "deterministic": True,
        "real_world_execution_allowed": False,
    }


def bind_rendered_text_hash(plan: dict[str, Any], rendered_text: str) -> dict[str, Any]:
    result = {**plan, "rendered_text_sha256": canonical_sha256(rendered_text)}
    return result


def enforce_output_length(
    plan: dict[str, Any],
    *,
    max_output_length: int,
) -> tuple[dict[str, Any], str]:
    """Drop complete optional units until the deterministic text fits."""

    result = {
        **plan,
        "render_items": [dict(item) for item in plan["render_items"]],
        "ordered_content_unit_ids": list(plan["ordered_content_unit_ids"]),
        "section_plan": [
            {**item, "content_unit_ids": list(item["content_unit_ids"])}
            for item in plan["section_plan"]
        ],
        "truncation_plan": {
            **plan["truncation_plan"],
            "omitted_content_unit_ids": list(
                plan["truncation_plan"]["omitted_content_unit_ids"]
            ),
        },
    }
    text = render_from_plan(result)
    while len(text) > max_output_length:
        removable = next(
            (
                item
                for item in reversed(result["render_items"])
                if item["claim_type"] not in MANDATORY_CLAIM_TYPES
            ),
            None,
        )
        if removable is None:
            raise ValueError("mandatory content exceeds max_output_length")
        identifier = removable["content_unit_id"]
        result["render_items"] = [
            item
            for item in result["render_items"]
            if item["content_unit_id"] != identifier
        ]
        result["ordered_content_unit_ids"] = [
            item
            for item in result["ordered_content_unit_ids"]
            if item != identifier
        ]
        for section in result["section_plan"]:
            section["content_unit_ids"] = [
                item
                for item in section["content_unit_ids"]
                if item != identifier
            ]
        result["section_plan"] = [
            item for item in result["section_plan"] if item["content_unit_ids"]
        ]
        result["truncation_plan"]["omitted_content_unit_ids"].append(identifier)
        result["truncation_plan"]["omitted_content_unit_ids"] = sorted(
            set(result["truncation_plan"]["omitted_content_unit_ids"])
        )
        text = render_from_plan(result)
    return result, text


__all__ = [
    "MANDATORY_CLAIM_TYPES",
    "bind_rendered_text_hash",
    "build_render_plan",
    "enforce_output_length",
]
