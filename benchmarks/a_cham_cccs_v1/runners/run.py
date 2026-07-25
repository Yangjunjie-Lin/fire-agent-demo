"""Run the Gold-blind correctness-small benchmark."""

from __future__ import annotations

import argparse
import json
from typing import Iterable

from ..dataset import build_correctness_small
from ..evaluator import evaluate
from ..methods import METHOD_REGISTRY, predict


IMPLEMENTED_METHODS = ("A-CHAM-CCCS-Oracle", "A-CHAM-CCCS-Reference")


def run_config(
    config: str, methods: Iterable[str] = IMPLEMENTED_METHODS
) -> dict[str, object]:
    if config != "correctness_small":
        raise ValueError("only the closed Batch 1 config 'correctness_small' is implemented")
    selected = tuple(methods)
    if not selected:
        raise ValueError("at least one method is required")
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

