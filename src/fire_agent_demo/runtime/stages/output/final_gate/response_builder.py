"""Final Gate-owned release notices and user-visible response packaging."""

from __future__ import annotations

from typing import Any

from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    USER_VISIBLE_RESPONSE_SCHEMA_VERSION,
    ClaimType,
    ReleaseRequirement,
    VisibilityClass,
)
from fire_agent_demo.runtime.stages.output.contracts.content_unit_factory import (
    build_content_unit,
)


def build_release_status_notice(release_status: str) -> dict[str, Any]:
    """Build the stable ContentUnit for the authoritative release status."""

    return build_content_unit(
        claim_type=ClaimType.RELEASE_STATUS_NOTICE,
        section="safety_boundary",
        authority_stage="final_gate",
        source_path="final_gate.release_status",
        visibility=VisibilityClass.PUBLIC_SAFE,
        requirement=ReleaseRequirement.FINAL_GATE_RELEASE,
        template_key="release_status_notice",
        template_arguments={"release_status": release_status},
        ordering_key="8900:release-status",
    )


def upsert_release_status_notice(
    units: list[dict[str, Any]], *, release_status: str
) -> list[dict[str, Any]]:
    """Replace any untrusted status notice with the Final Gate-owned unit."""

    retained = [
        item
        for item in units
        if item.get("claim_type") != ClaimType.RELEASE_STATUS_NOTICE.value
    ]
    retained.append(build_release_status_notice(release_status))
    return sorted(retained, key=lambda item: item["ordering_key"])


def build_user_visible_response(
    *,
    output_language: str,
    supported_languages: list[str],
    release_status: str,
    display_text: str,
    visible_units: list[dict[str, Any]],
    visible_actions: list[dict[str, Any]],
    citations: list[dict[str, Any]],
) -> dict[str, Any]:
    """Package the already-classified and filtered Final Gate response."""

    visible_ids = [item["content_unit_id"] for item in visible_units]
    visible_id_set = set(visible_ids)
    return {
        "schema_version": USER_VISIBLE_RESPONSE_SCHEMA_VERSION,
        "language": (
            output_language if output_language in supported_languages else "und"
        ),
        "release_status": release_status,
        "display_text": display_text,
        "visible_content_unit_ids": visible_ids,
        "visible_actions": visible_actions,
        "visible_blocked_notices": [
            item["blocked_action_id"]
            for item in visible_units
            if item.get("blocked_action_id")
        ],
        "pending_confirmations": [
            item["confirmation_id"]
            for item in visible_units
            if item.get("confirmation_id")
        ],
        "citations": [
            item for item in citations if item.get("content_unit_id") in visible_id_set
        ],
        "safety_notice_present": "safety_boundary_notice"
        in {item.get("claim_type") for item in visible_units},
        "real_world_execution_allowed": False,
    }


__all__ = [
    "build_release_status_notice",
    "build_user_visible_response",
    "upsert_release_status_notice",
]
