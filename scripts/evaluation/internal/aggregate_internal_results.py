#!/usr/bin/env python3
"""Aggregate internal evaluation artifacts under outputs/evaluation/internal."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[3]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import argparse
from pathlib import Path

from scripts.evaluation.internal._bootstrap import REPO_ROOT
from scripts.evaluation.internal._isolation import refuse_forbidden_imports
from scripts.evaluation.internal._subprocess import record_manifest, run_python_script


DEFAULT_INPUT = REPO_ROOT / "outputs" / "evaluation" / "internal"


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    args = parser.parse_args(argv)
    script = (
        REPO_ROOT
        / "scripts"
        / "evaluation"
        / "live_models"
        / "analyze_capability_results.py"
    )
    code = run_python_script(script, ["--input", args.input])
    record_manifest(
        Path(args.input) / "aggregate",
        command="aggregate",
        exit_code=code,
        details={"input": args.input, "delegated_script": script.as_posix()},
    )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
