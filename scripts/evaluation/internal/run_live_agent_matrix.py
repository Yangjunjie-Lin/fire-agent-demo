#!/usr/bin/env python3
"""Canonical live Agent prediction matrix for Internal System Evaluation."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[3]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

from scripts.evaluation.internal._isolation import (
    refuse_deepeval_credentials,
    refuse_forbidden_imports,
)
from scripts.evaluation.internal.predictions.run_live_agent_matrix import (
    main as _impl_main,
)


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    refuse_deepeval_credentials(live=True)
    return _impl_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
