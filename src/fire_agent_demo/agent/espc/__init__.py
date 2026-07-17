"""Deprecated compatibility alias for the pre-ESCP package spelling."""

from fire_agent_demo.agent.escp import *  # noqa: F401,F403
from fire_agent_demo.agent.escp import ESCPConfig, run_escp

ESPCConfig = ESCPConfig
run_espc = run_escp

__all__ = ["ESCPConfig", "run_escp", "ESPCConfig", "run_espc"]
