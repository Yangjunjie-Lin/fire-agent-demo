"""Research-grade external baseline and controlled replacement evaluation."""

from .contracts import (
    CandidateBoundaryError,
    CandidateDecision,
    CandidateDecisionProvider,
    map_candidate_decision,
)
from .scoring import (
    SCORE_WEIGHTS,
    deterministic_safety_score,
    dynamic_assurance_score,
    evaluate_safety_eligibility,
    full_capability_score,
    rag_total_score,
    universal_total_score,
)

__all__ = [
    "CandidateBoundaryError",
    "CandidateDecision",
    "CandidateDecisionProvider",
    "SCORE_WEIGHTS",
    "deterministic_safety_score",
    "dynamic_assurance_score",
    "evaluate_safety_eligibility",
    "full_capability_score",
    "map_candidate_decision",
    "rag_total_score",
    "universal_total_score",
]
