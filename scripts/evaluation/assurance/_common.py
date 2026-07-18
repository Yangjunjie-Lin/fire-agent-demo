"""Unified offline assurance-suite command dispatch."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
ASSURANCE_ROOT = Path(__file__).resolve().parent
SUITES = ("safety", "release")


def parse_suite(description: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--suite",
        choices=(*SUITES, "all"),
        default="all",
        help="Assurance suite to execute (default: all).",
    )
    return parser.parse_args()


def run_suite_scripts(
    *,
    suite: str,
    scripts: dict[str, str | None],
) -> int:
    selected = SUITES if suite == "all" else (suite,)
    environment = dict(os.environ)
    src = str(ROOT / "src")
    current = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        os.pathsep.join((src, current)) if current else src
    )
    for name in selected:
        relative = scripts.get(name)
        if relative is None:
            continue
        completed = subprocess.run(
            [sys.executable, str(ASSURANCE_ROOT / name / relative)],
            cwd=ROOT,
            env=environment,
            check=False,
        )
        if completed.returncode:
            return int(completed.returncode)
    return 0


__all__ = ["ASSURANCE_ROOT", "ROOT", "SUITES", "parse_suite", "run_suite_scripts"]
