"""Deprecated Resource Admin CLI import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import(
    "fire_agent_demo.resource_admin.cli",
    "fire_agent_demo.control_planes.resource_admin.cli",
)

from fire_agent_demo.control_planes.resource_admin.cli.commands import main

__all__ = ["main"]
