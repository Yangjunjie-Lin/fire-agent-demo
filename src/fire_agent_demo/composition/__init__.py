"""Deterministic natural-language composition and final release gate."""

from fire_agent_demo.composition.briefing_builder import (
    build_composition_result,
    build_structured_briefing,
)
from fire_agent_demo.composition.final_gate import apply_final_gate
from fire_agent_demo.composition.release_certificate import (
    verify_release_certificate,
    verify_release_certificate_with_context,
)
from fire_agent_demo.composition.renderer import render_briefing, render_from_plan

__all__ = [
    "apply_final_gate",
    "build_composition_result",
    "build_structured_briefing",
    "render_briefing",
    "render_from_plan",
    "verify_release_certificate",
    "verify_release_certificate_with_context",
]

