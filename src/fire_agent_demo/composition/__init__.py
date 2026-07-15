"""Deterministic natural-language composition and final release gate."""

from fire_agent_demo.composition.briefing_builder import build_structured_briefing
from fire_agent_demo.composition.final_gate import apply_final_gate
from fire_agent_demo.composition.renderer import render_briefing

__all__ = ["apply_final_gate", "build_structured_briefing", "render_briefing"]

