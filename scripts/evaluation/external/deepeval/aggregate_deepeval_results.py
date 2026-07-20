#!/usr/bin/env python3
"""Aggregate external DeepEval Judge metrics under the external output root."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[4]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import argparse
from pathlib import Path

from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT
from scripts.evaluation.external.deepeval._isolation import refuse_forbidden_imports
from scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics import (
    analyze_capability_results,
)


DEFAULT_INPUT = REPO_ROOT / "outputs" / "evaluation" / "external" / "deepeval"


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    args = parser.parse_args(argv)
    analyze_capability_results(args.input)
    Path(args.input, "aggregate").mkdir(parents=True, exist_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
