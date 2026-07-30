"""Versioned deterministic configuration for the canonical mode selector."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from ..contracts.common import stable_hash


SELECTOR_NAME = "a_cham_assurance_mode_selector"
SELECTOR_VERSION = "1.0.1"


@dataclass(frozen=True, slots=True)
class ModeSelectionConfig:
    selector_name: str = SELECTOR_NAME
    selector_version: str = SELECTOR_VERSION
    max_proof_paths_per_target: int = 4096
    max_cut_sets_per_target: int = 2048
    max_cut_size: int | None = 8
    max_graph_depth: int = 32
    criticality_labels: tuple[str, ...] = ("CRITICAL", "HIGH")
    fail_closed_critical_uncertainty: bool = True

    def __post_init__(self) -> None:
        for field in (
            "max_proof_paths_per_target",
            "max_cut_sets_per_target",
            "max_graph_depth",
        ):
            if getattr(self, field) < 1:
                raise ValueError(f"{field} must be positive")
        if self.max_cut_size is not None and self.max_cut_size < 1:
            raise ValueError("max_cut_size must be positive when provided")

    def config_hash(self) -> str:
        return stable_hash(asdict(self))


__all__ = [
    "SELECTOR_NAME",
    "SELECTOR_VERSION",
    "ModeSelectionConfig",
]
