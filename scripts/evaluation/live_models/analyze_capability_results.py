#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

This shim is intentionally ambiguous and must not be used as a canonical
entrypoint. Call the plane-specific aggregators instead:

  Internal: scripts/evaluation/internal/metrics/aggregate.py
  External: scripts/evaluation/external/deepeval/metrics/aggregate_judge_metrics.py
"""

from __future__ import annotations

import warnings

warnings.warn(
    "scripts.evaluation.live_models.analyze_capability_results is deprecated and "
    "must not be used as a shared plane runner. Use the Internal or External "
    "plane aggregator. Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)


def analyze_capability_results(*args, **kwargs):  # noqa: ANN001,ANN002
    raise RuntimeError(
        "shared live_models analyze_capability_results shim refuses to run; "
        "use scripts.evaluation.internal.metrics.aggregate or "
        "scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics"
    )


def main(argv: list[str] | None = None) -> int:
    print(
        "ERROR: shared live_models analyze_capability_results shim refuses to run. "
        "Use scripts.evaluation.internal.metrics.aggregate or "
        "scripts.evaluation.external.deepeval.metrics.aggregate_judge_metrics.",
        flush=True,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
