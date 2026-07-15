from pathlib import Path
from typing import Any

from fire_agent_demo.resource_admin.services.common import open_repository


class ExperimentService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)
    def lineage(self, run_id: str | None = None) -> dict[str, Any]:
        experiments = self.repository.list_experiments()
        if run_id: experiments = [item for item in experiments if item["run_id"] == run_id]
        return {"schema_version": "fireagent-experiment-lineage-v1", "experiments": experiments, "relations": [item for item in self.repository.list_relations() if item["relation_type"] in {"USES_BUNDLE", "USES_RUNTIME", "USES_DATASET", "PRODUCES_REPORT", "FREEZES"}], "formal_experiments_only": True, "missing_manifests_not_indexed": True}
