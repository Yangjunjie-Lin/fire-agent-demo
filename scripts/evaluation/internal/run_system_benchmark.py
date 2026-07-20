#!/usr/bin/env python3
"""Run offline internal system benchmarks via existing assurance scripts."""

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
from scripts.evaluation.internal._subprocess import record_manifest, run_python_script


DEFAULT_OUTPUT = REPO_ROOT / "outputs" / "evaluation" / "internal" / "benchmark"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("safety", "release", "all"), default="all")
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)
    script = REPO_ROOT / "scripts" / "evaluation" / "assurance" / "run_benchmark.py"
    code = run_python_script(script, ["--suite", args.suite])
    record_manifest(
        Path(args.output_root),
        command="benchmark",
        exit_code=code,
        details={"suite": args.suite, "delegated_script": script.as_posix()},
    )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
