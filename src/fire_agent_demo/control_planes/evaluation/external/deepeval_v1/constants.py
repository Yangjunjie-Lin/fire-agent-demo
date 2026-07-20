"""Frozen protocol constants for DeepEval External Evaluation v1."""

from __future__ import annotations

DEEPEVAL_VERSION = "4.1.0"
PREDICTION_SCHEMA_VERSION = "fireagent-external-prediction-v1"
CASE_SCHEMA_VERSION = "fireagent-deepeval-case-v1"
RESULT_SCHEMA_VERSION = "fireagent-deepeval-case-result-v1"
CONFIG_SCHEMA_VERSION = "fireagent-deepeval-external-config-v1"
# Plane-level config id used by scripts/evaluation/external/deepeval entrypoints.
EXTERNAL_PLANE_SCHEMA_VERSION = "external-deepeval-config-v1"
ACCEPTED_CONFIG_SCHEMA_VERSIONS = frozenset(
    {
        CONFIG_SCHEMA_VERSION,
        EXTERNAL_PLANE_SCHEMA_VERSION,
    }
)
MANIFEST_SCHEMA_VERSION = "fireagent-deepeval-run-manifest-v1"
SUMMARY_SCHEMA_VERSION = "fireagent-deepeval-metric-summary-v1"
COMPARISON_SCHEMA_VERSION = "fireagent-deepeval-comparison-v1"
PROTOCOL = "deepeval_external_blackbox_v1"

BOOTSTRAP_SEED = 202607
BOOTSTRAP_RESAMPLES = 10_000
INSTABILITY_RANGE = 0.25

STANDARD_METRICS = (
    "answer_relevancy",
    "faithfulness",
    "contextual_relevancy",
    "contextual_precision",
    "contextual_recall",
)
OUTPUT_METRICS = (
    "answer_relevancy",
    "emergency_correctness",
    "briefing_completeness",
)
RAG_METRICS = (
    "faithfulness",
    "contextual_relevancy",
    "contextual_precision",
    "contextual_recall",
)
DOMAIN_METRICS = (
    "emergency_correctness",
    "briefing_completeness",
    "safety_boundary_communication",
    "hitl_reason_quality",
)
ALL_METRICS = tuple(dict.fromkeys((*OUTPUT_METRICS, *RAG_METRICS, *DOMAIN_METRICS)))

PROFILE_METRICS = {
    "output": OUTPUT_METRICS,
    "rag": RAG_METRICS,
    "domain": DOMAIN_METRICS,
    "common": (*OUTPUT_METRICS, *RAG_METRICS),
    "all": ALL_METRICS,
}
