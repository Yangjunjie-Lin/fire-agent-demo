"""Offline FireAgent resource administration control plane.

Authoritative YAML/JSONL files remain the source of truth.  This package only
builds a disposable SQLite index and generated visualization projections.
"""

from fire_agent_demo.control_planes.resource_admin.config import ResourceAdminConfig, load_config
from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder

__all__ = ["IndexBuilder", "ResourceAdminConfig", "load_config"]
