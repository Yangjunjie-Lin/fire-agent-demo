#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

Call the plane-specific plotters instead:

  Internal: scripts/evaluation/internal/plotting/plot_internal_results.py
  External: scripts/evaluation/external/deepeval/plotting/plot_external_results.py
"""

from __future__ import annotations

import warnings

warnings.warn(
    "scripts.evaluation.live_models.plot_capability_results is deprecated and "
    "must not be used as a shared plane runner. Use the Internal or External "
    "plane plotter. Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)


def plot_capability_results(*args, **kwargs):  # noqa: ANN001,ANN002
    raise RuntimeError(
        "shared live_models plot_capability_results shim refuses to run; "
        "use scripts.evaluation.internal.plotting.plot_internal_results or "
        "scripts.evaluation.external.deepeval.plotting.plot_external_results"
    )


def main(argv: list[str] | None = None) -> int:
    print(
        "ERROR: shared live_models plot_capability_results shim refuses to run. "
        "Use scripts.evaluation.internal.plotting.plot_internal_results or "
        "scripts.evaluation.external.deepeval.plotting.plot_external_results.",
        flush=True,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
