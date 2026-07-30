"""Deterministic Dependency Compiler configuration."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from ..contracts.common import stable_hash
from .contracts import COMPILER_NAME, COMPILER_VERSION


@dataclass(frozen=True, slots=True)
class DependencyCompilerConfig:
    compiler_name: str = COMPILER_NAME
    compiler_version: str = COMPILER_VERSION
    support_score_threshold: float = 0.7
    critical_support_score_threshold: float = 0.7
    evidence_entailment_threshold: float = 0.5
    require_source_version_for_critical: bool = True
    allowed_rule_authorities: tuple[str, ...] = (
        "policy_bundle",
        "rule_registry",
        "sop_registry",
        "statutory_authority",
    )
    allowed_evidence_authorities: tuple[str, ...] = (
        "evidence_registry",
        "reviewed_evidence",
        "official_source",
    )
    allowed_state_authorities: tuple[str, ...] = (
        "state_source",
        "dynamic_state_layer",
        "temporal_dynamic_state_materializer",
        "offline_fixture",
    )

    def __post_init__(self) -> None:
        for field in (
            "support_score_threshold",
            "critical_support_score_threshold",
            "evidence_entailment_threshold",
        ):
            value = getattr(self, field)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{field} must be in [0,1]")

    def config_hash(self) -> str:
        return stable_hash(asdict(self))


__all__ = ["DependencyCompilerConfig"]
