"""Deprecated compatibility alias for the pre-ESCP package spelling."""

from fire_agent_demo.runtime.stages.decision.escp import ESCPConfig, run_escp

ESPCConfig = ESCPConfig
run_espc = run_escp

__all__ = ["ESCPConfig", "run_escp", "ESPCConfig", "run_espc"]
