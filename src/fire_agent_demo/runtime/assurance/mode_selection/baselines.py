"""Independent non-A-CHAM baseline routers for evaluation only."""

from __future__ import annotations

from .contracts import ImpactFeatures, SegmentAnalysis
from .enums import AssuranceResponseMode


class ThresholdRouterBaseline:
    """Severity/count/ratio baseline; it deliberately knows no graph analysis."""

    name = "Threshold Router"

    def select(self, *, impact: ImpactFeatures) -> str:
        if impact.hard_block_detected:
            return AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK.value
        if (
            impact.affected_action_count == 0
            and impact.affected_step_count == 0
            and not impact.release_obligation_loss
        ):
            return AssuranceResponseMode.NO_OP.value
        if impact.critical_assurance_lost or impact.affected_step_ratio >= 0.5:
            return AssuranceResponseMode.GLOBAL_REPLAN.value
        return AssuranceResponseMode.LOCAL_REPAIR.value


class FullReplanAlwaysBaseline:
    name = "Full-Replan-Always"

    def select(self, *, impact: ImpactFeatures) -> str:
        if (
            impact.affected_action_count == 0
            and impact.affected_step_count == 0
            and not impact.release_obligation_loss
            and not impact.hard_block_detected
        ):
            return AssuranceResponseMode.NO_OP.value
        return AssuranceResponseMode.GLOBAL_REPLAN.value


class BlockOnAnyCriticalBaseline:
    name = "Block-on-Any-Critical"

    def select(self, *, impact: ImpactFeatures) -> str:
        if impact.hard_block_detected or impact.critical_assurance_lost:
            return AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK.value
        if impact.affected_action_count == 0 and impact.affected_step_count == 0:
            return AssuranceResponseMode.NO_OP.value
        return AssuranceResponseMode.LOCAL_REPAIR.value


class LocalByScopeBaseline:
    name = "Local-by-Scope"

    def select(self, *, impact: ImpactFeatures, segments: SegmentAnalysis) -> str:
        if impact.hard_block_detected:
            return AssuranceResponseMode.IMMEDIATE_SAFE_BLOCK.value
        if impact.affected_action_count == 0 and impact.affected_step_count == 0:
            return AssuranceResponseMode.NO_OP.value
        if len(segments.segments) <= 1:
            return AssuranceResponseMode.LOCAL_REPAIR.value
        return AssuranceResponseMode.GLOBAL_REPLAN.value


__all__ = [
    "BlockOnAnyCriticalBaseline",
    "FullReplanAlwaysBaseline",
    "LocalByScopeBaseline",
    "ThresholdRouterBaseline",
]
