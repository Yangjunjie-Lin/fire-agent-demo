"""Gold-side evaluators, deliberately separate from method runners."""

from .metrics import evaluate_prediction, aggregate_metrics
from .evaluator import evaluate_run, evaluate_dataset

__all__ = ["aggregate_metrics", "evaluate_dataset", "evaluate_prediction", "evaluate_run"]
