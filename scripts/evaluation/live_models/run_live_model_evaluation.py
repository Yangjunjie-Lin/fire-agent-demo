#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

Canonical entrypoints:
  Internal: scripts/evaluation/internal/run_internal_system_evaluation.py
  External: scripts/evaluation/external/deepeval/run_external_deepeval.py
"""

from __future__ import annotations

import sys
import warnings

warnings.warn(
    "scripts.evaluation.live_models.run_live_model_evaluation is deprecated. "
    "Use the Internal or External canonical runners. Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)

print(
    "ERROR: shared live_models runner shim refuses to dispatch mixed planes. "
    "Use run_internal_system_evaluation.py or run_external_deepeval.py.",
    file=sys.stderr,
)
raise SystemExit(2)
