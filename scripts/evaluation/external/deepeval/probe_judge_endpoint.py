#!/usr/bin/env python3
"""Shim: Judge endpoint probe for the external DeepEval plane."""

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
import sys

from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT
from scripts.evaluation.external.deepeval._isolation import (
    refuse_agent_credentials,
    refuse_forbidden_imports,
    resolve_judge_model,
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

    # Import only after credential/isolation checks.
    from scripts.evaluation.live_models.probe_judge_endpoint import (  # noqa: WPS433
        probe_judge_endpoint,
    )

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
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
    return 2 if result.get("protocol_result") == "judge_model_unresolved" else 0


if __name__ == "__main__":
    raise SystemExit(main())
