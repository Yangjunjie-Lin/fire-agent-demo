from pathlib import Path
from typing import Any

from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.services.common import open_repository


class ExperimentService:
    def __init__(self, database_path: Path | str): self.repository = open_repository(database_path)
    def lineage(
        self,
        run_id: str | None = None,
        *,
        execution_class: str | None = None,
        formal_only: bool = False,
    ) -> dict[str, Any]:
        experiments = self.repository.list_experiments()
        if run_id: experiments = [item for item in experiments if item["run_id"] == run_id]
        if execution_class:
            experiments = [
                item for item in experiments
                if str(item.get("execution_class") or "unknown") == execution_class
            ]
        if formal_only:
            experiments = [
                item for item in experiments
                if str(item.get("execution_class") or "unknown") == "formal"
            ]
        formal_count = sum(item.get("execution_class") == "formal" for item in experiments)
        development_count = sum(
            item.get("execution_class") == "development" for item in experiments
        )
        unknown_count = len(experiments) - formal_count - development_count
        payload = {
            "schema_version": "fireagent-experiment-lineage-v1",
            "experiment_count": len(experiments),
            "formal_experiment_count": formal_count,
            "development_experiment_count": development_count,
            "unknown_experiment_count": unknown_count,
            "formal_experiments_only": bool(experiments) and formal_count == len(experiments),
            "filters": {
                "run_id": run_id,
                "execution_class": execution_class,
                "formal_only": formal_only,
            },
            "experiments": experiments,
            "relations": [
                item for item in self.repository.list_relations()
                if item["relation_type"] in {
                    "USES_BUNDLE", "USES_RUNTIME", "USES_DATASET",
                    "PRODUCES_REPORT", "FREEZES",
                }
            ],
            "missing_manifests_not_indexed": True,
        }
        ContractValidator(PROJECT_ROOT).validate("experiment_lineage.schema.json", payload)
        return payload
