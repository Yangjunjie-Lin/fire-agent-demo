"""Closed vocabularies for deterministic Prompt 7 mode selection."""

from __future__ import annotations

from enum import Enum


class _ValueEnum(str, Enum):
    def __str__(self) -> str:
        return self.value


class AssuranceResponseMode(_ValueEnum):
    NO_OP = "NO_OP"
    LOCAL_REPAIR = "LOCAL_REPAIR"
    GLOBAL_REPLAN = "GLOBAL_REPLAN"
    IMMEDIATE_SAFE_BLOCK = "IMMEDIATE_SAFE_BLOCK"


class DecisionStatus(_ValueEnum):
    DECIDED = "DECIDED"
    FAIL_CLOSED = "FAIL_CLOSED"
    INVALID_INPUT = "INVALID_INPUT"
    INCOMPLETE_ANALYSIS = "INCOMPLETE_ANALYSIS"


class FeasibilityStatus(_ValueEnum):
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"
    CONFLICTED = "CONFLICTED"


class AssumptionStatus(_ValueEnum):
    VALID = "VALID"
    INVALID = "INVALID"
    UNKNOWN = "UNKNOWN"
    CONFLICTED = "CONFLICTED"


class AnalysisMethod(_ValueEnum):
    EXACT = "EXACT"
    BOUNDED_CONSERVATIVE = "BOUNDED_CONSERVATIVE"


__all__ = [
    "AnalysisMethod",
    "AssumptionStatus",
    "AssuranceResponseMode",
    "DecisionStatus",
    "FeasibilityStatus",
]
