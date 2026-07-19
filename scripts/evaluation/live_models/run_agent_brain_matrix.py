#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

Canonical entrypoint:
  scripts/evaluation/internal/predictions/run_live_agent_matrix.py
"""

from __future__ import annotations

import warnings

warnings.warn(
    "scripts.evaluation.live_models.run_agent_brain_matrix is deprecated; "
    "use scripts.evaluation.internal.predictions.run_live_agent_matrix. "
    "Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)

from scripts.evaluation.internal.predictions.run_live_agent_matrix import (  # noqa: E402,F401
    main,
    run_agent_brain_matrix,
)

if __name__ == "__main__":
    raise SystemExit(main())
