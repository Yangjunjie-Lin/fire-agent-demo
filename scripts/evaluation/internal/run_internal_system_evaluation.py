#!/usr/bin/env python3
"""Canonical entrypoint for Internal End-to-End System Evaluation."""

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
import os
from pathlib import Path
import sys

from scripts.evaluation.internal._bootstrap import REPO_ROOT
from scripts.evaluation.internal._budget import RunBudgetLedger
from scripts.evaluation.internal._isolation import (
    refuse_deepeval_credentials,
    refuse_forbidden_imports,
)
from scripts.evaluation.internal._subprocess import write_json
from scripts.evaluation.internal.aggregate_internal_results import main as aggregate_main
from scripts.evaluation.internal.build_development_provenance_fixture import (
    build_fixture as build_development_provenance_fixture,
)
from scripts.evaluation.internal.export_frozen_predictions import main as export_main
from scripts.evaluation.internal.probe_agent_endpoint import main as probe_main
from scripts.evaluation.internal.run_live_agent_matrix import main as predictions_main
from scripts.evaluation.internal.run_system_ablations import main as ablations_main
from scripts.evaluation.internal.run_system_benchmark import main as benchmark_main
from scripts.evaluation.internal.run_system_robustness import main as robustness_main
from scripts.evaluation.internal.run_system_security import main as security_main


DEFAULT_OUTPUT_ROOT = REPO_ROOT / "outputs" / "evaluation" / "internal"
DEFAULT_CONFIG = REPO_ROOT / "configs" / "evaluation" / "internal_system_evaluation_v1.yaml"
COMMANDS = (
    "benchmark",
    "security",
    "robustness",
    "ablations",
    "live-probe",
    "live-predictions",
    "aggregate",
    "plot",
    "export-predictions",
    "all-offline",
)
LIVE_COMMANDS = frozenset({"live-probe", "live-predictions"})


def _plot_main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    parser = argparse.ArgumentParser(description="Plot internal aggregate CSVs")
    parser.add_argument("--input", default=str(DEFAULT_OUTPUT_ROOT / "tables"))
    args = parser.parse_args(argv)
    from scripts.evaluation.internal.plotting.plot_internal_results import (  # noqa: WPS433
        plot_capability_results,
    )

    plot_capability_results(args.input, plane="internal")
    return 0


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Pass subcommand-specific flags after the command name.",
    )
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

    output_root = Path(args.output_root)
    output_root.mkdir(parents=True, exist_ok=True)

    ledger: RunBudgetLedger | None = None
    ledger_path = budget_path or args.budget_ledger
    if ledger_path:
        ledger = RunBudgetLedger.load_or_create(
            ledger_path,
            max_requests=int(os.getenv("LIVE_API_MAX_REQUESTS", "20")),
            max_total_tokens=int(os.getenv("LIVE_API_MAX_TOTAL_TOKENS", "200000")),
        )

    if args.command in LIVE_COMMANDS:
        refuse_deepeval_credentials(live=True)
        if ledger is not None:
            command_args = _apply_budget_to_argv(command_args, ledger)

    dispatch = {
        "benchmark": benchmark_main,
        "security": security_main,
        "robustness": robustness_main,
        "ablations": ablations_main,
        "live-probe": probe_main,
        "live-predictions": predictions_main,
        "aggregate": aggregate_main,
        "plot": _plot_main,
        "export-predictions": export_main,
    }

    if args.command == "all-offline":
        codes: dict[str, int] = {}
        for name in ("benchmark", "security", "robustness", "ablations"):
            codes[name] = int(dispatch[name](command_args))
            if codes[name] != 0:
                break
        if not any(codes.values()):
            build_development_provenance_fixture(
                output_root / "predictions" / "offline_development_contract"
            )
            codes["development-provenance-fixture"] = 0
        if not any(codes.values()):
            codes["aggregate"] = int(
                dispatch["aggregate"](["--input", str(output_root)])
            )
        if not any(codes.values()):
            codes["plot"] = int(
                dispatch["plot"](["--input", str(output_root / "tables")])
            )
        write_json(
            output_root / "manifests" / "all_offline_manifest.json",
            {
                "schema_version": "internal-all-offline-manifest-v1",
                "exit_codes": codes,
                "config": args.config,
                "output_root": output_root.as_posix(),
            },
        )
        return max(codes.values()) if codes else 0

    return int(dispatch[args.command](command_args))


if __name__ == "__main__":
    raise SystemExit(main())
