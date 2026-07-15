"""Research report wrapper for deterministic SAFE-Router evaluation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.evaluation.brain_router.eval_safe_router import (
    DEFAULT_CASES,
    evaluate,
    load_cases,
)


def evaluate_research(cases: list[dict]) -> dict:
    payload = evaluate(cases)
    payload["stage"] = "deterministic_safe_router_research_evaluation_v1"
    payload["research_questions"] = [
        "deterministic_input_parsing_accuracy",
        "scenario_classification_accuracy",
        "risk_tag_accuracy",
        "routing_accuracy",
        "evidence_requirement_accuracy",
    ]
    return payload


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()
    print(json.dumps(evaluate_research(load_cases(args.cases)), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

