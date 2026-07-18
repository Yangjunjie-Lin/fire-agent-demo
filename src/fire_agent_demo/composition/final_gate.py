"""Deprecated Final Gate import path."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.compatibility.output import apply_final_gate

warn_deprecated_import(
    "fire_agent_demo.composition.final_gate",
    "fire_agent_demo.runtime.stages.output.final_gate",
)

__all__ = ["apply_final_gate"]
