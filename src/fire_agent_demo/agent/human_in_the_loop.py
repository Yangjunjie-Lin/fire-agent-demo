"""Deprecated HITL import façade."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.runtime.stages.safety.hitl import (
    HumanInTheLoop,
    run_human_in_the_loop,
)

warn_deprecated_import(
    "fire_agent_demo.agent.human_in_the_loop",
    "fire_agent_demo.runtime.stages.safety.hitl",
)

__all__ = ["HumanInTheLoop", "run_human_in_the_loop"]
