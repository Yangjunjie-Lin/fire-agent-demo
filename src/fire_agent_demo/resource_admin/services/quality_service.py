from pathlib import Path
from typing import Any

from fire_agent_demo.resource_admin.services.common import open_repository


class QualityService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)
    def list(self, *, severity: str | None = None, asset_id: str | None = None) -> list[dict[str, Any]]: return self.repository.list_quality_issues(severity=severity, asset_id=asset_id)
