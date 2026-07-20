#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

Canonical entrypoint:
  scripts/evaluation/external/deepeval/evaluation/run_deepeval_core.py
"""

from __future__ import annotations

import warnings

warnings.warn(
    "scripts.evaluation.live_models.run_frozen_deepeval is deprecated; "
    "use scripts.evaluation.external.deepeval.evaluation.run_deepeval_core. "
    "Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)

from scripts.evaluation.external.deepeval.evaluation.run_deepeval_core import (  # noqa: E402,F401
    DEFAULT_OUTPUT_ROOT,
    main,
    run_frozen_deepeval,
)

if __name__ == "__main__":
    raise SystemExit(main())
