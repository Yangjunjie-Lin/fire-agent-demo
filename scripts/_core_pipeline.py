"""Deprecated script entrypoint for the full pipeline.

Prefer:
    from fire_agent_demo.pipeline import run_full_pipeline
"""

from __future__ import annotations

import warnings

from fire_agent_demo.pipeline import orchestrator as _orch

# Re-export the full public surface for legacy importlib loaders/tests.
globals().update({name: getattr(_orch, name) for name in dir(_orch) if not name.startswith("_")})
run_full_pipeline = _orch.run_full_pipeline

warnings.warn(
    "scripts._core_pipeline is deprecated; import fire_agent_demo.pipeline instead.",
    DeprecationWarning,
    stacklevel=2,
)
