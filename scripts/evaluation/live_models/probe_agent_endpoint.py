#!/usr/bin/env python3
"""Compatibility shim — removed after 2026-10-01.

Canonical entrypoint:
  scripts/evaluation/internal/capabilities/probe_agent_endpoint.py
"""

from __future__ import annotations

import warnings

warnings.warn(
    "scripts.evaluation.live_models.probe_agent_endpoint is deprecated; "
    "use scripts.evaluation.internal.capabilities.probe_agent_endpoint. "
    "Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)

from scripts.evaluation.internal.capabilities.probe_agent_endpoint import (  # noqa: E402,F401
    _exit_code_for_result,
    main,
    probe_agent_endpoint,
)

if __name__ == "__main__":
    raise SystemExit(main())
