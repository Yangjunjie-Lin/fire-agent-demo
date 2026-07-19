#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

This shim is intentionally ambiguous and must not be used as a canonical
entrypoint. Call the plane-specific aggregators instead:

  Internal: scripts/evaluation/internal/metrics/aggregate.py
  External: scripts/evaluation/external/deepeval/metrics/aggregate_judge_metrics.py
"""

from __future__ import annotations

import sys
import warnings

warnings.warn(
    "scripts.evaluation.live_models.analyze_capability_results is deprecated and "
    "must not be used as a shared plane runner. Use the Internal or External "
    "plane aggregator. Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)

print(
    "ERROR: shared live_models analyze_capability_results shim refuses to run. "
    "Use scripts.evaluation.internal.metrics.aggregate or "
    "scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics.",
    file=sys.stderr,
)
raise SystemExit(2)
