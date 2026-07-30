"""Generator-side validation and regeneration checks."""

from __future__ import annotations

from typing import Any, Mapping

from ..contracts import DAPBenchInstance, validate_instance
from .formal import regenerate_instance


def validate_generated_instance(instance: DAPBenchInstance) -> list[str]:
    return validate_instance(instance)


def regeneration_matches(manifest: Mapping[str, Any], instance: DAPBenchInstance) -> bool:
    regenerated = regenerate_instance(manifest)
    return regenerated.to_dict() == instance.to_dict()


__all__ = ["regeneration_matches", "validate_generated_instance"]
