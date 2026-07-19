#!/usr/bin/env python3
"""Aggregate external DeepEval artifacts under the external output root."""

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
import os
from pathlib import Path
import subprocess
import sys

from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT
from scripts.evaluation.external.deepeval._isolation import refuse_forbidden_imports


DEFAULT_INPUT = REPO_ROOT / "outputs" / "evaluation" / "external" / "deepeval"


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
    env = dict(os.environ)
    src = str(REPO_ROOT / "src")
    current = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        os.pathsep.join((str(REPO_ROOT), src, current))
        if current
        else os.pathsep.join((str(REPO_ROOT), src))
    )
    completed = subprocess.run(
        [sys.executable, str(script), "--input", args.input],
        cwd=REPO_ROOT,
        env=env,
        check=False,
    )
    Path(args.input, "aggregate").mkdir(parents=True, exist_ok=True)
    return int(completed.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
