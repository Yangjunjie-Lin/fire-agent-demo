"""Deterministic presentation-only composition."""

from fire_agent_demo.runtime.stages.output.composer.briefing_builder import (
    build_composition_result,
    build_structured_briefing,
)
from fire_agent_demo.runtime.stages.output.composer.renderer import render_briefing, render_from_plan

__all__ = [
    "build_composition_result",
    "build_structured_briefing",
    "render_briefing",
    "render_from_plan",
]
