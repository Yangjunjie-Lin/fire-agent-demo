"""Compatibility helpers for deprecated live_models shims — removed after 2026-10-01.

Compatibility shim. Emits DeprecationWarning. Removal target: 2026-10-01.
"""

from __future__ import annotations

import warnings

warnings.warn(
    "scripts.evaluation.live_models._common is deprecated; "
    "use fire_agent_demo.shared.evaluation_primitives and plane-local "
    "_live_common modules. Removal target: 2026-10-01.",
    DeprecationWarning,
    stacklevel=2,
)

from scripts.evaluation.internal._live_common import *  # noqa: F401,F403
