"""Deprecated compatibility alias for the pre-ESCP package spelling."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import(
    "fire_agent_demo.agent.espc",
    "fire_agent_demo.runtime.stages.decision.escp",
)

from fire_agent_demo.runtime.stages.decision.escp import ESCPConfig, run_escp

ESPCConfig = ESCPConfig
run_espc = run_escp

__all__ = ["ESCPConfig", "run_escp", "ESPCConfig", "run_espc"]
