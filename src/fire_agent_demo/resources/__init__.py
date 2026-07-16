"""FireAgent Resource Bundle infrastructure."""

from __future__ import annotations

from fire_agent_demo.resources.loader import load_resource_bundle
from fire_agent_demo.resources.manifest import build_resource_manifest
from fire_agent_demo.resources.health import assert_resource_health, build_resource_health_report
from fire_agent_demo.resources.validation import validate_resource_bundle

__all__ = [
    "build_resource_manifest",
    "build_resource_health_report",
    "assert_resource_health",
    "load_resource_bundle",
    "validate_resource_bundle",
]
