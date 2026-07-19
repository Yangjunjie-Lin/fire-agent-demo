#!/usr/bin/env python3
"""Shim: generate frozen Agent Brain predictions for the internal plane."""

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
from scripts.evaluation.internal._isolation import (
    refuse_deepeval_credentials,
    refuse_forbidden_imports,
)
from scripts.evaluation.internal._subprocess import run_python_script


DEFAULT_OUTPUT = REPO_ROOT / "outputs" / "evaluation" / "internal" / "predictions"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True)
    parser.add_argument("--provider-config", required=True)
    parser.add_argument(
        "--experiment-config",
        default="configs/evaluation/live_model_capability_v1.yaml",
    )
    parser.add_argument(
        "--capabilities",
        default=str(
            REPO_ROOT
            / "outputs"
            / "evaluation"
            / "internal"
            / "capabilities"
            / "agent_endpoint_capabilities.json"
        ),
    )
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--variants", nargs="+", required=True)
    parser.add_argument("--repetitions", type=int, default=1)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output-root", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--run-id")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--formal", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument("--max-requests", type=int, default=20)
    parser.add_argument("--max-total-tokens", type=int, default=200000)
    parser.add_argument("--max-concurrency", type=int, default=1)
    parser.add_argument("--stop-after-failures", type=int, default=3)
    return parser


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    refuse_deepeval_credentials(live=True)
    args = build_parser().parse_args(argv)
    if args.max_concurrency != 1:
        raise ValueError("live Agent Brain concurrency must remain 1")
    script = (
        REPO_ROOT / "scripts" / "evaluation" / "live_models" / "run_agent_brain_matrix.py"
    )
    forwarded = [
        "--cases",
        args.cases,
        "--provider-config",
        args.provider_config,
        "--experiment-config",
        args.experiment_config,
        "--capabilities",
        args.capabilities,
        "--models",
        *args.models,
        "--variants",
        *args.variants,
        "--repetitions",
        str(args.repetitions),
        "--output-root",
        args.output_root,
        "--max-requests",
        str(args.max_requests),
        "--max-total-tokens",
        str(args.max_total_tokens),
        "--max-concurrency",
        str(args.max_concurrency),
        "--stop-after-failures",
        str(args.stop_after_failures),
    ]
    if args.limit is not None:
        forwarded.extend(["--limit", str(args.limit)])
    if args.run_id:
        forwarded.extend(["--run-id", args.run_id])
    if args.resume:
        forwarded.append("--resume")
    if args.dry_run:
        forwarded.append("--dry-run")
    if args.formal:
        forwarded.append("--formal")
    if args.confirm_paid_run:
        forwarded.append("--confirm-paid-run")
    Path(args.output_root).mkdir(parents=True, exist_ok=True)
    return run_python_script(script, forwarded)


if __name__ == "__main__":
    raise SystemExit(main())
