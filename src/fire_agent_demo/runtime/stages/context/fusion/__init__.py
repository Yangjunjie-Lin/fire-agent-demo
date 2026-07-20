"""Rule–evidence–state fusion and canonical provenance registry."""

from fire_agent_demo.runtime.stages.context.fusion.evidence_registry import (
    build_evidence_registry,
    select_supports_for_action,
)

__all__ = ["build_evidence_registry", "select_supports_for_action"]
