"""Deprecated aggregate output-stage façade."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.runtime.stages.output.composer import (
    build_composition_result,
    build_structured_briefing,
    render_briefing,
    render_from_plan,
)
from fire_agent_demo.compatibility.output import apply_final_gate
from fire_agent_demo.runtime.stages.output.final_gate import (
    verify_release_certificate,
    verify_release_certificate_with_context,
)

warn_deprecated_import(
    "fire_agent_demo.composition",
    "fire_agent_demo.runtime.stages.output",
)

__all__ = [
    "apply_final_gate",
    "build_composition_result",
    "build_structured_briefing",
    "render_briefing",
    "render_from_plan",
    "verify_release_certificate",
    "verify_release_certificate_with_context",
]
