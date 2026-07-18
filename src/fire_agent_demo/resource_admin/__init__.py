"""Deprecated Resource Admin import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import(
    "fire_agent_demo.resource_admin",
    "fire_agent_demo.control_planes.resource_admin",
)

from fire_agent_demo.control_planes.resource_admin import (
    IndexBuilder,
    ResourceAdminConfig,
    load_config,
)

__all__ = ["IndexBuilder", "ResourceAdminConfig", "load_config"]
