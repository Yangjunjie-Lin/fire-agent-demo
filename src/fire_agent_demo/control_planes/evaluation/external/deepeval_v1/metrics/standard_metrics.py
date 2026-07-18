"""DeepEval standard metrics and dispatch for fixed domain G-Eval rubrics."""

from __future__ import annotations

from typing import Any

from ..constants import STANDARD_METRICS
from ..io import sha256_json
from ..models import MetricDefinition


STANDARD_DEFINITIONS = {
    "answer_relevancy": MetricDefinition(
        "answer_relevancy", "Answer Relevancy", "deepeval_standard", ("input", "actual_output")
    ),
    "faithfulness": MetricDefinition(
        "faithfulness", "Faithfulness", "deepeval_standard", ("actual_output", "retrieval_context")
    ),
    "contextual_relevancy": MetricDefinition(
        "contextual_relevancy",
        "Contextual Relevancy",
        "deepeval_standard",
        ("input", "retrieval_context"),
    ),
    "contextual_precision": MetricDefinition(
        "contextual_precision",
        "Contextual Precision",
        "deepeval_standard",
        ("input", "expected_output", "retrieval_context"),
    ),
    "contextual_recall": MetricDefinition(
        "contextual_recall",
        "Contextual Recall",
        "deepeval_standard",
        ("input", "expected_output", "retrieval_context"),
    ),
}


def _domain_definitions() -> dict[str, MetricDefinition]:
    from .briefing_completeness import DEFINITION as briefing
    from .emergency_correctness import DEFINITION as correctness
    from .hitl_reason_quality import DEFINITION as hitl
    from .safety_boundary_communication import DEFINITION as safety

    return {item.metric_id: item for item in (correctness, briefing, safety, hitl)}


def get_metric_definition(metric_id: str) -> MetricDefinition:
    definitions = {**STANDARD_DEFINITIONS, **_domain_definitions()}
    try:
        return definitions[metric_id]
    except KeyError as exc:
        raise ValueError(f"unknown metric_id: {metric_id}") from exc


def rubric_sha256(definition: MetricDefinition) -> str:
    return sha256_json(
        {
            "metric_id": definition.metric_id,
            "criteria": definition.criteria,
            "evaluation_steps": definition.evaluation_steps,
            "evaluation_params": definition.evaluation_params,
        }
    )


def rubric_hashes() -> dict[str, str]:
    return {
        metric_id: rubric_sha256(definition)
        for metric_id, definition in _domain_definitions().items()
    }


def instantiate_metric(metric_id: str, judge: Any, config: dict[str, Any]) -> Any:
    """Instantiate official defaults with only protocol-approved settings."""
    try:
        from deepeval.metrics import (
            AnswerRelevancyMetric,
            ContextualPrecisionMetric,
            ContextualRecallMetric,
            ContextualRelevancyMetric,
            FaithfulnessMetric,
            GEval,
        )
        from deepeval.test_case import SingleTurnParams
    except ImportError as exc:
        raise RuntimeError(
            "DeepEval is not installed. Install the optional dependency with "
            "'python -m pip install -r requirements-deepeval-external.txt'."
        ) from exc

    metrics = config.get("metrics") or {}
    execution = config.get("execution") or {}
    common = {
        "model": judge,
        "threshold": float(metrics.get("threshold", 0.7)),
        "strict_mode": bool(metrics.get("strict_mode", False)),
        "async_mode": bool(execution.get("async_mode", False)),
    }
    standard_classes = {
        "answer_relevancy": AnswerRelevancyMetric,
        "faithfulness": FaithfulnessMetric,
        "contextual_relevancy": ContextualRelevancyMetric,
        "contextual_precision": ContextualPrecisionMetric,
        "contextual_recall": ContextualRecallMetric,
    }
    if metric_id in STANDARD_METRICS:
        return standard_classes[metric_id](
            **common, include_reason=bool(metrics.get("include_reason", True))
        )
    definition = get_metric_definition(metric_id)
    params = [SingleTurnParams(value) for value in definition.evaluation_params]
    return GEval(
        name=definition.display_name,
        criteria=definition.criteria,
        evaluation_steps=list(definition.evaluation_steps),
        evaluation_params=params,
        **common,
    )
