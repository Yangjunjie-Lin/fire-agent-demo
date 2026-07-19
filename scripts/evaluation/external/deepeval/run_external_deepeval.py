#!/usr/bin/env python3
"""Canonical entrypoint for External DeepEval Black-Box Evaluation."""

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
from scripts.evaluation.external.deepeval._budget import RunBudgetLedger
from scripts.evaluation.external.deepeval._isolation import refuse_forbidden_imports
from scripts.evaluation.external.deepeval.aggregate_deepeval_results import (
    main as aggregate_main,
)
from scripts.evaluation.external.deepeval.export_deepeval_report import main as export_main
from scripts.evaluation.external.deepeval.probe_judge_endpoint import main as probe_main
from scripts.evaluation.external.deepeval.run_deepeval import main as evaluate_main
from scripts.evaluation.external.deepeval.validate_prediction_bundle import (
    main as validate_main,
)


DEFAULT_OUTPUT_ROOT = REPO_ROOT / "outputs" / "evaluation" / "external" / "deepeval"
DEFAULT_CONFIG = REPO_ROOT / "configs" / "evaluation" / "external_deepeval_v1.yaml"
COMMANDS = (
    "probe",
    "validate-bundle",
    "evaluate",
    "aggregate",
    "plot",
    "calibrate",
    "export-report",
)
LIVE_COMMANDS = frozenset({"probe", "evaluate"})


def _extract_option(argv: list[str], option: str) -> tuple[list[str], str | None]:
    if option not in argv:
        return argv, None
    index = argv.index(option)
    if index + 1 >= len(argv):
        raise ValueError(f"{option} requires a value")
    value = argv[index + 1]
    return argv[:index] + argv[index + 2 :], value


def _apply_budget_to_argv(argv: list[str], ledger: RunBudgetLedger) -> list[str]:
    max_requests, max_tokens = ledger.stage_limits()
    filtered: list[str] = []
    skip_next = False
    for item in argv:
        if skip_next:
            skip_next = False
            continue
        if item in {"--max-requests", "--max-total-tokens"}:
            skip_next = True
            continue
        filtered.append(item)
    filtered.extend(
        ["--max-requests", str(max(max_requests, 0)), "--max-total-tokens", str(max_tokens)]
    )
    return filtered


def _plot_main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    parser = argparse.ArgumentParser(description="Plot external aggregate CSVs")
    parser.add_argument("--input", default=str(DEFAULT_OUTPUT_ROOT / "aggregate"))
    args = parser.parse_args(argv)
    script = (
        REPO_ROOT / "scripts" / "evaluation" / "live_models" / "plot_capability_results.py"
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
        [sys.executable, str(script), "--input", args.input, "--plane", "external"],
        cwd=REPO_ROOT,
        env=env,
        check=False,
    )
    return int(completed.returncode)


def _calibrate_main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    script = REPO_ROOT / "scripts" / "evaluation" / "external" / "calibrate_deepeval_judge.py"
    env = dict(os.environ)
    src = str(REPO_ROOT / "src")
    current = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        os.pathsep.join((str(REPO_ROOT), src, current))
        if current
        else os.pathsep.join((str(REPO_ROOT), src))
    )
    completed = subprocess.run(
        [sys.executable, str(script), *(argv or ())],
        cwd=REPO_ROOT,
        env=env,
        check=False,
    )
    return int(completed.returncode)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT_ROOT))
    parser.add_argument("--budget-ledger", default=None)
    parser.add_argument("command", choices=COMMANDS)
    parser.add_argument("command_args", nargs=argparse.REMAINDER)
    return parser


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    raw = list(argv if argv is not None else sys.argv[1:])
    raw, budget_path = _extract_option(raw, "--budget-ledger")
    args = build_parser().parse_args(raw)
    command_args = list(args.command_args or [])
    if command_args and command_args[0] == "--":
        command_args = command_args[1:]

    Path(args.output_root).mkdir(parents=True, exist_ok=True)
    ledger: RunBudgetLedger | None = None
    ledger_path = budget_path or args.budget_ledger
    if ledger_path:
        ledger = RunBudgetLedger.load_or_create(
            ledger_path,
            max_requests=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")),
            max_total_tokens=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")),
        )

    if args.command in LIVE_COMMANDS and ledger is not None:
        command_args = _apply_budget_to_argv(command_args, ledger)

    dispatch = {
        "probe": probe_main,
        "validate-bundle": validate_main,
        "evaluate": evaluate_main,
        "aggregate": aggregate_main,
        "plot": _plot_main,
        "calibrate": _calibrate_main,
        "export-report": export_main,
    }
    return int(dispatch[args.command](command_args))


if __name__ == "__main__":
    raise SystemExit(main())
