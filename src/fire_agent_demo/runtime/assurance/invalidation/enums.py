"""Closed vocabularies for Prompt 6 invalidation."""

from __future__ import annotations

from enum import Enum


class _ValueEnum(str, Enum):
    def __str__(self) -> str:
        return self.value


class AssuranceChangeEventType(_ValueEnum):
    STATE_CHANGED = "STATE_CHANGED"
    STATE_EXPIRED = "STATE_EXPIRED"
    SENSOR_CONFLICT = "SENSOR_CONFLICT"
    EVIDENCE_CONTRADICTED = "EVIDENCE_CONTRADICTED"
    RULE_SUPERSEDED = "RULE_SUPERSEDED"
    CONFIRMATION_EXPIRED = "CONFIRMATION_EXPIRED"
    RESOURCE_VERSION_CHANGED = "RESOURCE_VERSION_CHANGED"
    HARD_BLOCK_ACTIVATED = "HARD_BLOCK_ACTIVATED"


class EventAdmissionStatus(_ValueEnum):
    ADMITTED = "ADMITTED"
    REJECTED = "REJECTED"
    DUPLICATE = "DUPLICATE"


class CertificateDisposition(_ValueEnum):
    REVOKE = "REVOKE"
    PRESERVE = "PRESERVE"
    RECHECK_REQUIRED = "RECHECK_REQUIRED"
    ALREADY_REVOKED = "ALREADY_REVOKED"
    INCOMPLETE = "INCOMPLETE"


class PropagationStatus(_ValueEnum):
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"
    INCOMPLETE = "INCOMPLETE"
    FAILED = "FAILED"


__all__ = [
    "AssuranceChangeEventType",
    "CertificateDisposition",
    "EventAdmissionStatus",
    "PropagationStatus",
]
