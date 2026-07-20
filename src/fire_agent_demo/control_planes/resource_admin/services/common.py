from __future__ import annotations

from pathlib import Path

from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database
from fire_agent_demo.control_planes.resource_admin.storage.repository import ResourceAdminRepository


def open_repository(database_path: Path | str) -> ResourceAdminRepository:
    path = Path(database_path)
    if not path.is_file():
        raise FileNotFoundError(f"resource-admin index not found: {path}; run build-index explicitly")
    return ResourceAdminRepository(connect_database(path))
