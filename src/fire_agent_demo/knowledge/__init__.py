"""Static rules, Fire KG and GraphRAG-style retrieval."""

from .evidence_retriever import EvidenceRetriever, retrieve_evidence
from .rule_matcher import RuleMatcher, match_rules

__all__ = [
    "EvidenceRetriever",
    "RuleMatcher",
    "match_rules",
    "retrieve_evidence",
]

