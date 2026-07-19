"""Compatibility shim for the former unified live-model evaluation entrypoint.

Deprecated: use the plane-specific canonical entrypoints instead.

Internal-safe commands forward to:
  scripts/evaluation/internal/run_internal_system_evaluation.py

Judge / DeepEval commands must use:
  scripts/evaluation/external/deepeval/run_external_deepeval.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


_DEPRECATION = (
    "DEPRECATED: scripts/evaluation/live_models/run_live_model_evaluation.py is a "
    "compatibility shim. Prefer scripts/evaluation/internal/run_internal_system_evaluation.py "
    "for agent probe/predictions/aggregate/plot, and "
    "scripts/evaluation/external/deepeval/run_external_deepeval.py for Judge/DeepEval."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("probe-agent", help="forward to internal live-probe")
    commands.add_parser("generate-predictions", help="forward to internal live-predictions")
    commands.add_parser("aggregate", help="forward to internal aggregate")
    commands.add_parser("plot", help="forward to internal plot")
    commands.add_parser(
        "probe-judge",
        help="removed from unified entry; use external runner",
    )
    commands.add_parser(
        "run-deepeval",
        help="removed from unified entry; use external runner",
    )
    commands.add_parser("all", help="forward to internal aggregate+plot")
    return parser


def main(argv: list[str] | None = None) -> int:
    print(_DEPRECATION, file=sys.stderr)
    raw = list(argv if argv is not None else sys.argv[1:])
    if not raw:
        build_parser().print_help()
        return 2

    command = raw[0]
    rest = raw[1:]

    if command in {"probe-judge", "run-deepeval"}:
        raise RuntimeError(
            f"{command!r} is no longer available on the unified live-model entrypoint. "
            "Use: python scripts/evaluation/external/deepeval/run_external_deepeval.py "
            f"{'probe' if command == 'probe-judge' else 'evaluate'} ..."
        )

    from scripts.evaluation.internal.run_internal_system_evaluation import (  # noqa: WPS433
        main as internal_main,
    )

    mapping = {
        "probe-agent": "live-probe",
        "generate-predictions": "live-predictions",
        "aggregate": "aggregate",
        "plot": "plot",
    }
    if command == "all":
        code = int(internal_main(["aggregate", *rest]))
        if code != 0:
            return code
        plot_input = ["--input", "outputs/evaluation/internal/aggregate"]
        if "--input" in rest:
            index = rest.index("--input")
            if index + 1 < len(rest):
                plot_input = ["--input", str(Path(rest[index + 1]) / "aggregate")]
        return int(internal_main(["plot", *plot_input]))

    if command not in mapping:
        build_parser().parse_args(raw)  # raises / shows help for unknown
        return 2
    return int(internal_main([mapping[command], *rest]))


if __name__ == "__main__":
    raise SystemExit(main())
