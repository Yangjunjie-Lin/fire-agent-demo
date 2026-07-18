from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.services.bundle_service import BundleService
from fire_agent_demo.control_planes.resource_admin.services.common import open_repository
from fire_agent_demo.control_planes.resource_admin.services.dashboard_service import DashboardService
from fire_agent_demo.control_planes.resource_admin.services.experiment_service import ExperimentService
from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService
from fire_agent_demo.control_planes.resource_admin.services.quality_service import QualityService
from fire_agent_demo.control_planes.resource_admin.visualization.graph_exporter import GraphExporter
from fire_agent_demo.control_planes.resource_admin.visualization.html_builder import json_table, page


class SiteExporter:
    """Build and validate the complete offline site before atomically publishing it."""

    def __init__(self, database_path: Path | str, *, repo_root: Path):
        self.database_path = Path(database_path)
        self.repo_root = Path(repo_root).resolve()
        self.contracts = ContractValidator(self.repo_root)

    def export(self, output_directory: Path | str, *, max_nodes: int = 500) -> dict[str, Any]:
        output = Path(output_directory).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        staging = output.with_name(f"{output.name}.tmp.{uuid.uuid4().hex}")
        backup = output.with_name(f"{output.name}.previous.{uuid.uuid4().hex}")
        try:
            manifest = self._generate(staging, max_nodes=max_nodes)
            self._publish(staging, output, backup)
            return manifest
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            if backup.exists() and not output.exists():
                os.replace(backup, output)
            raise
        finally:
            shutil.rmtree(backup, ignore_errors=True)

    def _generate(self, output: Path, *, max_nodes: int) -> dict[str, Any]:
        output.mkdir(parents=True)
        data_dir = output / "data"
        graph_dir = data_dir / "graphs"
        graph_dir.mkdir(parents=True)
        repository = open_repository(self.database_path)

        dashboard = DashboardService(self.database_path).overview()
        reviews = repository.list_reviews()
        review_payload = {
            "schema_version": "fireagent-resource-review-payload-v1",
            "review_count": len(reviews),
            "reviews": reviews,
        }
        quality = QualityService(self.database_path).report()
        bundles = repository.list_bundles()
        comparison = None
        if len(bundles) >= 2:
            comparison = BundleService(self.repo_root).compare(
                bundles[0]["config_path"], bundles[1]["config_path"]
            )
        bundle_payload = {
            "schema_version": "fireagent-resource-bundle-comparison-v1",
            "bundles": bundles,
            "comparison": comparison,
        }
        experiments = ExperimentService(self.database_path).lineage()

        self.contracts.validate("dashboard.schema.json", dashboard)
        self.contracts.validate("review_payload.schema.json", review_payload)
        self.contracts.validate("quality_report.schema.json", quality)
        self.contracts.validate("bundle_comparison.schema.json", bundle_payload)
        self.contracts.validate("experiment_lineage.schema.json", experiments)
        if comparison is not None:
            self.contracts.validate("bundle_diff.schema.json", comparison)

        graph_service = GraphService(self.database_path)
        graphs: dict[str, dict[str, Any]] = {}
        view_files = {
            "all": "all.json", "lineage": "lineage.json",
            "rule-evidence": "rule_evidence.json", "review": "review.json",
            "experiment": "experiment.json", "quality": "quality.json",
        }
        for view, filename in view_files.items():
            payload = graph_service.query(view=view, max_nodes=max_nodes)
            self.contracts.validate("graph.schema.json", payload)
            graphs[view] = payload
            self._write_json(graph_dir / filename, payload)
        bundle_index: dict[str, str] = {}
        for bundle in bundles:
            bundle_id = str(bundle["bundle_id"])
            key = f"bundle:{bundle_id}"
            filename = "bundle_" + self._safe_name(bundle_id) + ".json"
            payload = graph_service.query(
                view="bundle", bundle_id=bundle_id, max_nodes=max_nodes
            )
            self.contracts.validate("graph.schema.json", payload)
            graphs[key] = payload
            bundle_index[bundle_id] = filename
            self._write_json(graph_dir / filename, payload)
        self._write_json(graph_dir / "bundle_index.json", bundle_index)

        if quality["issue_count"]:
            quality_graph = graphs["quality"]
            if not any(node["type"] == "quality_issue" for node in quality_graph["nodes"]):
                raise ValueError("quality graph omitted all quality issue nodes")
            if not any(edge["type"] == "HAS_QUALITY_ISSUE" for edge in quality_graph["edges"]):
                raise ValueError("quality graph omitted all HAS_QUALITY_ISSUE edges")

        self._write_json(data_dir / "dashboard.json", dashboard)
        self._write_json(data_dir / "reviews.json", review_payload)
        self._write_json(data_dir / "quality.json", quality)
        self._write_json(data_dir / "bundles.json", bundle_payload)
        self._write_json(data_dir / "experiments.json", experiments)

        cards = "".join(
            f'<div class="card"><div class="muted">{label}</div><div class="value">{value}</div></div>'
            for label, value in (
                ("Assets", dashboard["asset_count"]),
                ("Normative Rule Context", dashboard["resource_layer_counts"].get("Normative Rule Context", 0)),
                ("Knowledge-Evidence Context", dashboard["resource_layer_counts"].get("Knowledge-Evidence Context", 0)),
                ("Operational State Context", dashboard["resource_layer_counts"].get("Operational State Context", 0)),
                ("Critical", dashboard["quality_severity_counts"].get("critical", 0)),
                ("Pending reviews", dashboard["pending_review"]),
                ("Formal blockers", dashboard["formal_policy_blockers"]),
                ("Experiments", dashboard["experiment_count"]),
            )
        )
        (output / "dashboard.html").write_text(
            page("Resource Dashboard", f'<div class="cards">{cards}</div><h2>Index metadata</h2><pre class="panel">{json.dumps(dashboard, ensure_ascii=False, indent=2)}</pre>', data=dashboard),
            encoding="utf-8",
        )
        GraphExporter(self.database_path).export_collection_html(output / "graph.html", graphs)
        (output / "review_queue.html").write_text(page("Review Queue", json_table(reviews, ["review_item_id", "candidate_id", "source_id", "status", "reviewer", "approved_for_ingestion", "stale_in_latest_run"]), data=review_payload), encoding="utf-8")
        (output / "quality_report.html").write_text(page("Quality Report", json_table(quality["issues"], ["severity", "issue_type", "asset_id", "related_asset_id", "message", "status"]), data=quality), encoding="utf-8")
        (output / "bundle_comparison.html").write_text(page("Bundle Validation & Comparison", f'<pre class="panel">{json.dumps(bundle_payload, ensure_ascii=False, indent=2)}</pre>', data=bundle_payload), encoding="utf-8")
        (output / "experiment_lineage.html").write_text(page("Experiment Lineage", json_table(experiments["experiments"], ["run_id", "execution_class", "status", "bundle_id", "resource_bundle_sha256", "runtime_config_sha256", "dataset_sha256", "output_path"]), data=experiments), encoding="utf-8")
        (output / "index.html").write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=dashboard.html"><a href="dashboard.html">Open FireAgent Resource Admin</a>', encoding="utf-8")

        manifest = {
            "schema_version": "fireagent-resource-admin-site-v1",
            "offline": True,
            "self_contained_html": True,
            "external_network_requests": 0,
            "telemetry": False,
            "api_keys": False,
            "graph_shas": {
                key: value["resource_admin_graph_sha256"] for key, value in graphs.items()
            },
            "files": sorted([*(path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file()), "manifest.json"]),
        }
        self.contracts.validate("site_manifest.schema.json", manifest)
        self._write_json(output / "manifest.json", manifest)
        return manifest

    @staticmethod
    def _publish(staging: Path, output: Path, backup: Path) -> None:
        moved_old = False
        if output.exists():
            os.replace(output, backup)
            moved_old = True
        try:
            os.replace(staging, output)
        except Exception:
            if moved_old and backup.exists():
                os.replace(backup, output)
            raise

    @staticmethod
    def _write_json(path: Path, payload: Any) -> None:
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

    @staticmethod
    def _safe_name(value: str) -> str:
        return "".join(char if char.isalnum() or char in {"-", "_"} else "_" for char in value)
