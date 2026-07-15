from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.resource_admin.services.bundle_service import BundleService
from fire_agent_demo.resource_admin.services.common import open_repository
from fire_agent_demo.resource_admin.services.dashboard_service import DashboardService
from fire_agent_demo.resource_admin.services.experiment_service import ExperimentService
from fire_agent_demo.resource_admin.services.graph_service import GraphService
from fire_agent_demo.resource_admin.visualization.graph_exporter import GraphExporter
from fire_agent_demo.resource_admin.visualization.html_builder import json_table, page


class SiteExporter:
    def __init__(self, database_path: Path | str, *, repo_root: Path): self.database_path = Path(database_path); self.repo_root = Path(repo_root).resolve()

    def export(self, output_directory: Path | str, *, max_nodes: int = 500) -> dict[str, Any]:
        output = Path(output_directory); output.mkdir(parents=True, exist_ok=True); data_dir = output / "data"; data_dir.mkdir(exist_ok=True)
        repository = open_repository(self.database_path)
        dashboard = DashboardService(self.database_path).overview(); graph = GraphService(self.database_path).query(view="all", max_nodes=max_nodes)
        reviews = repository.list_reviews(); quality = repository.list_quality_issues(); bundles = repository.list_bundles(); experiments = ExperimentService(self.database_path).lineage()
        payloads = {"dashboard.json": dashboard, "graph.json": graph, "reviews.json": reviews, "quality.json": quality, "bundles.json": bundles, "experiments.json": experiments}
        for name, payload in payloads.items(): (data_dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        cards = ''.join(f'<div class="card"><div class="muted">{label}</div><div class="value">{value}</div></div>' for label, value in (("Assets", dashboard["asset_count"]), ("4A", dashboard["resource_layer_counts"].get("4A", 0)), ("4B", dashboard["resource_layer_counts"].get("4B", 0)), ("Critical", dashboard["quality_severity_counts"].get("critical", 0)), ("Pending reviews", dashboard["pending_review"]), ("Eligible bundles", dashboard["bundle_status"]["eligible"]), ("Experiments", dashboard["experiment_count"])))
        (output / "dashboard.html").write_text(page("Resource Dashboard", f'<div class="cards">{cards}</div><h2>Index metadata</h2><pre class="panel">{json.dumps(dashboard, ensure_ascii=False, indent=2)}</pre>', data=dashboard), encoding="utf-8")
        GraphExporter(self.database_path).export_html(output / "graph.html", graph)
        (output / "review_queue.html").write_text(page("Review Queue", json_table(reviews, ["review_item_id", "candidate_id", "source_id", "status", "reviewer", "approved_for_ingestion", "stale_in_latest_run"]), data=reviews), encoding="utf-8")
        (output / "quality_report.html").write_text(page("Quality Report", json_table(quality, ["severity", "issue_type", "asset_id", "related_asset_id", "message", "status"]), data=quality), encoding="utf-8")
        bundle_diff: dict[str, Any] = {"bundles": bundles}
        if len(bundles) >= 2:
            bundle_diff["comparison"] = BundleService(self.repo_root).compare(bundles[0]["config_path"], bundles[1]["config_path"])
        (output / "bundle_comparison.html").write_text(page("Bundle Validation & Comparison", f'<pre class="panel">{json.dumps(bundle_diff, ensure_ascii=False, indent=2)}</pre>', data=bundle_diff), encoding="utf-8")
        (output / "experiment_lineage.html").write_text(page("Experiment Lineage", json_table(experiments["experiments"], ["run_id", "status", "bundle_id", "resource_bundle_sha256", "runtime_config_sha256", "dataset_sha256", "output_path"]), data=experiments), encoding="utf-8")
        (output / "index.html").write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0;url=dashboard.html"><a href="dashboard.html">Open FireAgent Resource Admin</a>', encoding="utf-8")
        manifest = {"schema_version": "fireagent-resource-admin-site-v1", "offline": True, "self_contained_html": True, "external_network_requests": 0, "telemetry": False, "api_keys": False, "files": sorted(path.relative_to(output).as_posix() for path in output.rglob("*") if path.is_file())}
        (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        return manifest
