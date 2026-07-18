from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.services.common import open_repository


class QualityService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)
    def list(self, *, severity: str | None = None, asset_id: str | None = None) -> list[dict[str, Any]]: return self.repository.list_quality_issues(severity=severity, asset_id=asset_id)

    def report(self, *, severity: str | None = None, asset_id: str | None = None) -> dict[str, Any]:
        issues = self.list(severity=severity, asset_id=asset_id)
        counts = Counter(str(item.get("severity") or "info") for item in issues)
        payload = {
            "schema_version": "fireagent-resource-quality-report-v1",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "index_build_id": (self.repository.latest_build() or {}).get("build_id"),
            "issue_count": len(issues),
            "severity_counts": {
                name: counts.get(name, 0)
                for name in ("critical", "high", "medium", "low", "info")
            },
            "issues": issues,
        }
        ContractValidator(PROJECT_ROOT).validate("quality_report.schema.json", payload)
        return payload
