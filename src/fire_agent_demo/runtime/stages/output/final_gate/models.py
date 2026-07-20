"""Release-authority models owned exclusively by the Final Gate."""

from __future__ import annotations

from enum import Enum

from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    FINAL_GATE_SCHEMA_VERSION,
    RELEASE_CERTIFICATE_SCHEMA_VERSION,
    USER_VISIBLE_RESPONSE_SCHEMA_VERSION,
)


class ReleaseStatus(str, Enum):
    RELEASED = "released"
    RELEASED_WITH_DISCLOSURES = "released_with_disclosures"
    ACTION_BRIEFING_WITHHELD = "action_briefing_withheld"
    AWAITING_HUMAN_CONFIRMATION = "awaiting_human_confirmation"
    BLOCKED_BY_SAFETY = "blocked_by_safety"
    BLOCKED_BY_INTEGRITY = "blocked_by_integrity"
    UNSUPPORTED_LANGUAGE_FAIL_CLOSED = "unsupported_language_fail_closed"
    UNAVAILABLE_FAIL_CLOSED = "unavailable_fail_closed"


__all__ = [
    "FINAL_GATE_SCHEMA_VERSION",
    "RELEASE_CERTIFICATE_SCHEMA_VERSION",
    "USER_VISIBLE_RESPONSE_SCHEMA_VERSION",
    "ReleaseStatus",
]
