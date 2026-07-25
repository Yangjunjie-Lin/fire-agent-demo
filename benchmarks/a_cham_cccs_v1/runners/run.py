"""Run the Gold-blind correctness-small benchmark."""

from __future__ import annotations

import argparse
import json
from typing import Iterable

from fire_agent_demo.research.a_cham_cccs.canonical import canonical_value

from ..dataset import (
    build_behavioural_adversarial,
    build_behavioural_small,
    build_correctness_small,
)
from ..evaluator import evaluate
from ..methods import METHOD_REGISTRY, predict, predict_behavioural
from ..behavioural import source_context_prediction


IMPLEMENTED_METHODS = ("A-CHAM-CCCS-Oracle", "A-CHAM-CCCS-Reference")
BEHAVIOURAL_METHODS = ("A-CHAM-CCCS-CART", "A-CHAM-CCCS-Context-Testing-Oracle")


def run_config(
    config: str, methods: Iterable[str] = IMPLEMENTED_METHODS
) -> dict[str, object]:
    selected = tuple(methods)
    if not selected:
        raise ValueError("at least one method is required")
    if config == "correctness_small":
        cases = build_correctness_small()
        rows = []
        for method_id in selected:
            if method_id not in METHOD_REGISTRY:
                raise KeyError(f"unknown CCCS method: {method_id}")
            for case in cases:
                # Only method_input crosses the method boundary; OracleGold stays in the evaluator.
                rows.append(evaluate(case, predict(case.method_input, method_id)))
        mismatch_count = sum(int(row["mismatch_count"]) for row in rows)
        return {
            "config": config,
            "methods": selected,
            "instance_count": len(cases),
            "evaluation_count": len(rows),
            "mismatch_count": mismatch_count,
            "formal_result": False,
            "rows": rows,
        }
    if config == "behavioural_small":
        generated = build_behavioural_small()
    elif config == "behavioural_adversarial":
        generated = build_behavioural_adversarial()
    else:
        raise ValueError("unknown CCCS benchmark config")
    if not set(selected) <= set(BEHAVIOURAL_METHODS):
        raise ValueError("behavioural configs require CART or source-context oracle methods")
    rows = []
    for instance, manifest in generated:
        gold = source_context_prediction(instance)
        for method_id in selected:
            # Gold is built solely by direct source-context testing and is not passed in.
            prediction = predict_behavioural(instance, method_id)
            mismatch = int(prediction.equivalence_digest != gold.equivalence_digest)
            is_cart = method_id == "A-CHAM-CCCS-CART"
            rows.append(
                {
                    "instance_id": instance.instance_id,
                    "domain": instance.domain,
                    "method_id": method_id,
                    "state_pair_count": prediction.state_pair_count,
                    "cart_equivalent_pair_count": (
                        prediction.cart_equivalent_pair_count
                        if is_cart
                        else gold.context_equivalent_pair_count
                    ),
                    "context_equivalent_pair_count": gold.context_equivalent_pair_count,
                    "agreement": not mismatch,
                    "mismatch_count": mismatch,
                    "equivalence_digest": prediction.equivalence_digest,
                    "witness_digest": prediction.witness_digest,
                    "iterations": prediction.iterations,
                    "manifest": canonical_value(manifest),
                }
            )
    mismatch_count = sum(int(row["mismatch_count"]) for row in rows)
    return {
        "config": config,
        "methods": selected,
        "instance_count": len(generated),
        "evaluation_count": len(rows),
        "mismatch_count": mismatch_count,
        "formal_result": False,
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--method", action="append", choices=tuple(METHOD_REGISTRY))
    args = parser.parse_args()
    try:
        result = run_config(args.config, args.method or IMPLEMENTED_METHODS)
    except (KeyError, ValueError, NotImplementedError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0 if result["mismatch_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
