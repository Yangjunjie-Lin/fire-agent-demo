"""Zero-tolerance exactness evaluation."""

from __future__ import annotations

from .contracts import BenchmarkCase, MethodPrediction


def evaluate(case: BenchmarkCase, prediction: MethodPrediction) -> dict[str, object]:
    gold = case.gold
    checks = {
        "open_product_state_exactness": (
            prediction.state_count == gold.state_count
            and prediction.state_digest == gold.state_digest
        ),
        "transition_relation_exactness": (
            prediction.transition_count == gold.transition_count
            and prediction.transition_digest == gold.transition_digest
        ),
    }
    return {
        "instance_id": case.method_input.instance_id,
        "domain": case.method_input.domain,
        "method_id": prediction.method_id,
        "checks": checks,
        "mismatch_count": sum(not value for value in checks.values()),
    }


__all__ = ["evaluate"]

