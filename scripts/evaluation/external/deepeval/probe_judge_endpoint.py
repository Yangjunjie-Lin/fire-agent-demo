#!/usr/bin/env python3
"""Canonical Judge endpoint probe for External DeepEval evaluation."""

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
from scripts.evaluation.external.deepeval._isolation import (
    refuse_agent_credentials,
    refuse_forbidden_imports,
    resolve_judge_model,
)
from scripts.evaluation.external.deepeval.capabilities.probe_judge_endpoint import (
    probe_judge_endpoint,
)


DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs"
    / "evaluation"
    / "external"
    / "deepeval"
    / "capabilities"
    / "judge_endpoint_capabilities.json"
)

EXIT_CODE_BY_STATUS = {
    "resolved": 0,
    "dry_run": 0,
    "judge_model_unresolved": 2,
    "both_protocols_unresolved": 3,
    "unresolved": 3,
    "authentication_failure": 4,
    "malformed_config": 5,
    "budget_exhausted": 6,
}


def _exit_code_for_result(result: dict) -> int:
    status = str(result.get("exit_status") or result.get("protocol_result") or "")
    if status in EXIT_CODE_BY_STATUS:
        return EXIT_CODE_BY_STATUS[status]
    if result.get("selected_adapter"):
        return 0
    return 3


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    refuse_agent_credentials(live=True)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--judge-model")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--confirm-paid-run", action="store_true")
    parser.add_argument("--max-requests", type=int, default=20)
    parser.add_argument("--max-total-tokens", type=int, default=200000)
    parser.add_argument("--max-concurrency", type=int, default=1)
    parser.add_argument("--stop-after-failures", type=int, default=3)
    args = parser.parse_args(argv)
    if args.max_concurrency != 1:
        raise ValueError("live Judge concurrency must remain 1")

    try:
        model = resolve_judge_model(args.judge_model)
    except SystemExit as exc:
        if int(exc.code or 0) == 2:
            print("judge_model_unresolved", file=sys.stderr)
            return 2
        raise

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    try:
        result = probe_judge_endpoint(
            output=args.output,
            judge_model=model,
            dry_run=args.dry_run,
            resume=args.resume,
            confirm_paid_run=args.confirm_paid_run,
            max_requests=args.max_requests,
            max_total_tokens=args.max_total_tokens,
            stop_after_failures=args.stop_after_failures,
        )
    except ValueError as exc:
        message = str(exc).lower()
        if "malformed" in message or "configuration" in message:
            print("malformed_config", file=sys.stderr)
            return 5
        raise
    except RuntimeError as exc:
        message = str(exc).lower()
        if "budget" in message or "exhausted" in message:
            print("budget_exhausted", file=sys.stderr)
            return 6
        raise
    return _exit_code_for_result(result)


if __name__ == "__main__":
    raise SystemExit(main())
