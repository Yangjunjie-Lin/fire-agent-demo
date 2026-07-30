"""Closed vocabularies for the ACTAH representation."""

from __future__ import annotations

from enum import Enum


class _ValueEnum(str, Enum):
    def __str__(self) -> str:
        return self.value


class ACTAHNodeType(_ValueEnum):
    ACTION = "ACTION"
    PLAN_STEP = "PLAN_STEP"
    SAFETY_OBLIGATION = "SAFETY_OBLIGATION"
    RULE = "RULE"
    EVIDENCE = "EVIDENCE"
    DYNAMIC_STATE = "DYNAMIC_STATE"
    PRECONDITION = "PRECONDITION"
    HUMAN_CONFIRMATION = "HUMAN_CONFIRMATION"
    HITL_CONFIRMATION = "HUMAN_CONFIRMATION"
    RESOURCE_VERSION = "RESOURCE_VERSION"
    RELEASE_OBLIGATION = "RELEASE_OBLIGATION"
    ASSURANCE_CERTIFICATE = "ASSURANCE_CERTIFICATE"
    EVENT = "EVENT"
    DYNAMIC_EVENT = "EVENT"


class AssuranceStatus(_ValueEnum):
    VALID = "VALID"
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"
    CONFLICTED = "CONFLICTED"


class ACTAHRelationType(_ValueEnum):
    SUPPORTS = "SUPPORTS"
    REQUIRES = "REQUIRES"
    SATISFIES = "SATISFIES"
    ENABLES = "ENABLES"
    CONTRADICTS = "CONTRADICTS"
    BLOCKS = "BLOCKS"
    CONFIRMS = "CONFIRMS"
    INVALIDATES = "INVALIDATES"
    DEPENDS_ON = "DEPENDS_ON"
    JUSTIFIES = "JUSTIFIES"
    CERTIFIES = "CERTIFIES"


class LogicalOperator(_ValueEnum):
    AND = "AND"
    OR = "OR"
    NOT = "NOT"
    THRESHOLD = "THRESHOLD"
    NONE = "NONE"


class AuthorityLevel(_ValueEnum):
    AGENT_BRAIN_CANDIDATE = "AGENT_BRAIN_CANDIDATE"
    ESCP_VERIFIED = "ESCP_VERIFIED"
    SAFETY_AUTHORITY = "SAFETY_AUTHORITY"
    HITL_AUTHORITY = "HITL_AUTHORITY"
    FINAL_GATE_AUTHORITY = "FINAL_GATE_AUTHORITY"
    RULE_AUTHORITY = "RULE_AUTHORITY"
    EVIDENCE_SOURCE = "EVIDENCE_SOURCE"
    STATE_SOURCE = "STATE_SOURCE"
    SYSTEM_DERIVED = "SYSTEM_DERIVED"


class GraphCompletenessStatus(_ValueEnum):
    COMPLETE = "COMPLETE"
    PARTIAL = "PARTIAL"
    INCOMPLETE = "INCOMPLETE"
    INVALID = "INVALID"


class ThresholdOperator(_ValueEnum):
    GT = "GT"
    GTE = "GTE"
    LT = "LT"
    LTE = "LTE"
    EQ = "EQ"
    NEQ = "NEQ"
    IN = "IN"
    NOT_IN = "NOT_IN"
    COUNT_GTE = "COUNT_GTE"
    CONFIDENCE_GTE = "CONFIDENCE_GTE"
    FRESHNESS_LTE = "FRESHNESS_LTE"


__all__ = [
    "ACTAHNodeType",
    "ACTAHRelationType",
    "AssuranceStatus",
    "AuthorityLevel",
    "GraphCompletenessStatus",
    "LogicalOperator",
    "ThresholdOperator",
]
