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
    unit_ids = [str(item.get("content_unit_id")) for item in units if isinstance(item, dict)]
    plan_ids = render_plan.get("ordered_content_unit_ids")
    plan_ids = plan_ids if isinstance(plan_ids, list) else []
    duplicate_units = len(set(unit_ids)) != len(unit_ids)
    duplicate_plan_ids = len(set(plan_ids)) != len(plan_ids)
    known_ids = set(unit_ids)
    ids_resolve = set(str(item) for item in plan_ids).issubset(known_ids)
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
        and ids_resolve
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
        "reason_codes": sorted(
            reason
            for condition, reason in (
                (duplicate_units, "duplicate_content_unit_id"),
                (duplicate_plan_ids, "duplicate_render_plan_content_unit_id"),
                (not ids_resolve, "render_plan_unknown_content_unit_id"),
                (not text_equal, "rendered_text_mismatch"),
                (not hash_equal, "rendered_text_hash_mismatch"),
                (not template_equal, "template_bundle_hash_mismatch"),
            )
            if condition
        ),
        "real_world_execution_allowed": False,
    }


__all__ = ["verify_render_integrity"]
