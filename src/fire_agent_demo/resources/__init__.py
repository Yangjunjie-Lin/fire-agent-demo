"""Deprecated resource-bundle import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import("fire_agent_demo.resources", "fire_agent_demo.shared.resources")

from fire_agent_demo.shared.resources import (
    build_resource_manifest,
    load_resource_bundle,
    validate_resource_bundle,
)
from fire_agent_demo.control_planes.resource_admin.resource_health import (
    assert_resource_health,
    build_resource_health_report,
)

__all__ = [
    "assert_resource_health",
    "build_resource_health_report",
    "build_resource_manifest",
    "load_resource_bundle",
    "validate_resource_bundle",
]
