#!/usr/bin/env python3
"""Shim: agent endpoint probe for the internal evaluation plane.

Delegates to ``scripts/evaluation/live_models/probe_agent_endpoint.py`` via
subprocess so this package does not import DeepEval or external judge code.
"""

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


DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs"
    / "evaluation"
    / "internal"
    / "capabilities"
    / "agent_endpoint_capabilities.json"
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-config", required=True)
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--variants", nargs="+", required=True)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--request-models", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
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
        REPO_ROOT / "scripts" / "evaluation" / "live_models" / "probe_agent_endpoint.py"
    )
    forwarded = [
        "--provider-config",
        args.provider_config,
        "--models",
        *args.models,
        "--variants",
        *args.variants,
        "--output",
        args.output,
        "--max-requests",
        str(args.max_requests),
        "--max-total-tokens",
        str(args.max_total_tokens),
        "--stop-after-failures",
        str(args.stop_after_failures),
    ]
    if args.request_models:
        forwarded.append("--request-models")
    if args.dry_run:
        forwarded.append("--dry-run")
    if args.resume:
        forwarded.append("--resume")
    if args.confirm_paid_run:
        forwarded.append("--confirm-paid-run")
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    return run_python_script(script, forwarded)


if __name__ == "__main__":
    raise SystemExit(main())
