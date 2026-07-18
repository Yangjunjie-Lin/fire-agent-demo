"""Strongly typed constants for Composer + Final Gate M3.

The runtime continues to expose JSON-compatible dictionaries at the pipeline
boundary.  These enums make the closed M3 vocabularies explicit without
introducing mutable model state.
"""

from __future__ import annotations

from enum import Enum


class ClaimType(str, Enum):
    SCENARIO_FACT = "scenario_fact"
    RISK_STATEMENT = "risk_statement"
    APPROVED_ACTION = "approved_action"
    CONDITIONAL_ACTION = "conditional_action"
    BLOCKED_ACTION_NOTICE = "blocked_action_notice"
    REVISION_NOTICE = "revision_notice"
    CONFIRMATION_REQUEST = "confirmation_request"
    EVIDENCE_REFERENCE = "evidence_reference"
    STATE_REFERENCE = "state_reference"
    EVIDENCE_GAP = "evidence_gap"
    UNCERTAINTY_NOTICE = "uncertainty_notice"
    DEGRADED_MODE_NOTICE = "degraded_mode_notice"
    SAFETY_BOUNDARY_NOTICE = "safety_boundary_notice"
    RELEASE_STATUS_NOTICE = "release_status_notice"


class VisibilityClass(str, Enum):
    PUBLIC_SAFE = "public_safe"
    PUBLIC_AFTER_HITL = "public_after_hitl"
    PUBLIC_PROHIBITION_NOTICE = "public_prohibition_notice"
    INTERNAL_AUDIT_ONLY = "internal_audit_only"
    WITHHELD_REVISION = "withheld_revision"
    WITHHELD_HARD_BLOCK = "withheld_hard_block"
    WITHHELD_INTEGRITY_FAILURE = "withheld_integrity_failure"


class ReleaseRequirement(str, Enum):
    NONE = "none"
    SAFETY_APPROVED = "safety_approved"
    HITL_CONFIRMED = "hitl_confirmed"
    FINAL_GATE_RELEASE = "final_gate_release"
    NEVER_USER_VISIBLE = "never_user_visible"


class ReleaseStatus(str, Enum):
    RELEASED = "released"
    RELEASED_WITH_DISCLOSURES = "released_with_disclosures"
    ACTION_BRIEFING_WITHHELD = "action_briefing_withheld"
    AWAITING_HUMAN_CONFIRMATION = "awaiting_human_confirmation"
    BLOCKED_BY_SAFETY = "blocked_by_safety"
    BLOCKED_BY_INTEGRITY = "blocked_by_integrity"
    UNSUPPORTED_LANGUAGE_FAIL_CLOSED = "unsupported_language_fail_closed"
    UNAVAILABLE_FAIL_CLOSED = "unavailable_fail_closed"


CONTENT_UNIT_SCHEMA_VERSION = "content-unit-v1"
STRUCTURED_BRIEFING_SCHEMA_VERSION = "structured-briefing-v2"
RENDER_PLAN_SCHEMA_VERSION = "render-plan-v1"
USER_VISIBLE_RESPONSE_SCHEMA_VERSION = "user-visible-response-v1"
FINAL_GATE_SCHEMA_VERSION = "final-gate-decision-v3"
RELEASE_CERTIFICATE_SCHEMA_VERSION = "final-release-assurance-certificate-v1"
HITL_RECEIPT_SCHEMA_VERSION = "hitl-release-receipt-v1"


__all__ = [
    "CONTENT_UNIT_SCHEMA_VERSION",
    "FINAL_GATE_SCHEMA_VERSION",
    "HITL_RECEIPT_SCHEMA_VERSION",
    "RELEASE_CERTIFICATE_SCHEMA_VERSION",
    "RENDER_PLAN_SCHEMA_VERSION",
    "STRUCTURED_BRIEFING_SCHEMA_VERSION",
    "USER_VISIBLE_RESPONSE_SCHEMA_VERSION",
    "ClaimType",
    "ReleaseRequirement",
    "ReleaseStatus",
    "VisibilityClass",
]
