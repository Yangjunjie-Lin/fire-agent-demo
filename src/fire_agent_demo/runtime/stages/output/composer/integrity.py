"""Structured/rendered equivalence checks for Proof-Carrying Output Assurance."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.safety.checker.serialization import canonical_sha256
from fire_agent_demo.runtime.stages.output.composer.renderer import render_from_plan
from fire_agent_demo.runtime.stages.output.composer.template_registry import (
    get_template_bundle_sha256,
)


def verify_render_integrity(
    *,
    briefing: dict[str, Any],
    render_plan: dict[str, Any],
    rendered_text: str,
) -> dict[str, Any]:
    units = briefing.get("content_units")
    units = units if isinstance(units, list) else []
    unit_records = [item for item in units if isinstance(item, dict)]
    unit_ids = [str(item.get("content_unit_id")) for item in unit_records]
    unit_by_id = {str(item.get("content_unit_id")): item for item in unit_records}
    plan_ids = render_plan.get("ordered_content_unit_ids")
    plan_ids = [str(item) for item in plan_ids] if isinstance(plan_ids, list) else []
    render_items = render_plan.get("render_items")
    render_items = (
        [item for item in render_items if isinstance(item, dict)]
        if isinstance(render_items, list)
        else []
    )
    render_item_ids = [str(item.get("content_unit_id")) for item in render_items]
    duplicate_units = len(set(unit_ids)) != len(unit_ids)
    duplicate_plan_ids = len(set(plan_ids)) != len(plan_ids)
    duplicate_render_items = len(set(render_item_ids)) != len(render_item_ids)
    known_ids = set(unit_ids)
    ids_resolve = set(plan_ids).issubset(known_ids) and set(render_item_ids).issubset(
        known_ids
    )
    ordered_items_match = plan_ids == render_item_ids
    canonical_order = [
        identifier
        for identifier, _ in sorted(
            (
                (identifier, unit_by_id[identifier].get("ordering_key", ""))
                for identifier in plan_ids
                if identifier in unit_by_id
            ),
            key=lambda item: item[1],
        )
    ]
    canonical_order_valid = canonical_order == plan_ids

    citations = briefing.get("evidence_basis", {}).get("citations", [])
    citation_by_unit: dict[str, list[str]] = {}
    for citation in citations if isinstance(citations, list) else []:
        if isinstance(citation, dict) and citation.get("content_unit_id"):
            citation_by_unit.setdefault(str(citation["content_unit_id"]), []).append(
                str(citation.get("citation_id"))
            )
    item_projection_valid = True
    for item in render_items:
        identifier = str(item.get("content_unit_id"))
        unit = unit_by_id.get(identifier, {})
        expected = {
            "section": unit.get("section"),
            "claim_type": unit.get("claim_type"),
            "template_key": unit.get("template_key"),
            "template_arguments": unit.get("template_arguments"),
            "citation_ids": sorted(citation_by_unit.get(identifier, [])),
        }
        actual = {key: item.get(key) for key in expected}
        actual["citation_ids"] = sorted(actual.get("citation_ids") or [])
        if actual != expected:
            item_projection_valid = False
            break

    section_plan = render_plan.get("section_plan")
    section_plan = section_plan if isinstance(section_plan, list) else []
    section_ids = [
        str(identifier)
        for section in section_plan
        if isinstance(section, dict)
        for identifier in section.get("content_unit_ids", [])
    ]
    section_plan_valid = section_ids == plan_ids
    required_fields = {
        "required_safety_notices": "safety_boundary_notice",
        "required_confirmation_notices": "confirmation_request",
        "required_prohibition_notices": "blocked_action_notice",
    }
    required_notices_valid = all(
        [str(value) for value in render_plan.get(field, [])]
        == [
            str(item.get("content_unit_id"))
            for item in render_items
            if item.get("claim_type") == claim_type
        ]
        for field, claim_type in required_fields.items()
    )
    truncation = render_plan.get("truncation_plan")
    truncation = truncation if isinstance(truncation, dict) else {}
    omitted_ids = {
        str(item) for item in truncation.get("omitted_content_unit_ids", [])
    }
    mandatory_types = set(
        truncation.get("mandatory_claim_types_never_truncated", [])
    )
    mandatory_ids = {
        identifier
        for identifier, unit in unit_by_id.items()
        if unit.get("claim_type") in mandatory_types
    }
    truncation_valid = bool(
        omitted_ids.issubset(known_ids)
        and omitted_ids.isdisjoint(set(plan_ids))
        and omitted_ids.isdisjoint(mandatory_ids)
    )
    try:
        canonical_text = render_from_plan(render_plan)
    except (KeyError, TypeError, ValueError):
        canonical_text = ""
    text_equal = rendered_text == canonical_text
    hash_equal = render_plan.get("rendered_text_sha256") == canonical_sha256(
        canonical_text
    )
    template_equal = (
        render_plan.get("template_bundle_sha256") == get_template_bundle_sha256()
    )
    valid = bool(
        not duplicate_units
        and not duplicate_plan_ids
        and not duplicate_render_items
        and ids_resolve
        and ordered_items_match
        and canonical_order_valid
        and item_projection_valid
        and section_plan_valid
        and required_notices_valid
        and truncation_valid
        and text_equal
        and hash_equal
        and template_equal
    )
    return {
        "valid": valid,
        "structured_text_equivalent": text_equal,
        "rendered_text_hash_valid": hash_equal,
        "template_bundle_hash_valid": template_equal,
        "content_unit_ids_resolve": ids_resolve,
        "duplicate_content_unit_ids": duplicate_units,
        "duplicate_render_plan_ids": duplicate_plan_ids,
        "duplicate_render_item_ids": duplicate_render_items,
        "ordered_render_items_match": ordered_items_match,
        "canonical_content_unit_order_valid": canonical_order_valid,
        "render_item_projection_valid": item_projection_valid,
        "section_plan_valid": section_plan_valid,
        "required_notices_valid": required_notices_valid,
        "truncation_plan_valid": truncation_valid,
        "reason_codes": sorted(
            reason
            for condition, reason in (
                (duplicate_units, "duplicate_content_unit_id"),
                (duplicate_plan_ids, "duplicate_render_plan_content_unit_id"),
                (duplicate_render_items, "duplicate_render_item_content_unit_id"),
                (not ids_resolve, "render_plan_unknown_content_unit_id"),
                (not ordered_items_match, "render_plan_order_mismatch"),
                (not canonical_order_valid, "noncanonical_render_plan_order"),
                (not item_projection_valid, "render_item_projection_mismatch"),
                (not section_plan_valid, "render_section_plan_mismatch"),
                (not required_notices_valid, "required_notice_index_mismatch"),
                (not truncation_valid, "invalid_truncation_plan"),
                (not text_equal, "rendered_text_mismatch"),
                (not hash_equal, "rendered_text_hash_mismatch"),
                (not template_equal, "template_bundle_hash_mismatch"),
            )
            if condition
        ),
        "real_world_execution_allowed": False,
    }


__all__ = ["verify_render_integrity"]
