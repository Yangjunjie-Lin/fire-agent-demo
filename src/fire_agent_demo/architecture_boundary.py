"""Deprecated architecture-boundary import façade."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import(
    "fire_agent_demo.architecture_boundary",
    "fire_agent_demo.runtime.contracts.architecture_boundary",
)

from fire_agent_demo.runtime.contracts.architecture_boundary import (
    ALLOWED_PROVIDER_IMPORT_PATHS,
    MODEL_BACKED_ONLINE_STAGES,
    BoundaryScanFinding,
    scan_single_llm_boundary,
)

__all__ = [
    "ALLOWED_PROVIDER_IMPORT_PATHS",
    "BoundaryScanFinding",
    "MODEL_BACKED_ONLINE_STAGES",
    "scan_single_llm_boundary",
]
