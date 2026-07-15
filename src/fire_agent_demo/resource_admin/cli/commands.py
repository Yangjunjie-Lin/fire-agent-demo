from __future__ import annotations

import json
import sys
import webbrowser
from pathlib import Path
from typing import Any

from fire_agent_demo.resource_admin.cli.parser import build_parser
from fire_agent_demo.resource_admin.cli.renderer import render
from fire_agent_demo.resource_admin.config import load_config
from fire_agent_demo.resource_admin.indexing.index_builder import IndexBuilder
from fire_agent_demo.resource_admin.services import AssetService, BundleService, DashboardService, ExperimentService, GraphService, ImpactService, QualityService, ReviewService
from fire_agent_demo.resource_admin.storage.database import connect_database
from fire_agent_demo.resource_admin.visualization.dashboard_exporter import SiteExporter
from fire_agent_demo.resource_admin.visualization.graph_exporter import GraphExporter
from fire_agent_demo.resource_admin.visualization.html_builder import page


def _write_bundle_diff(config, args, payload: dict[str, Any]) -> None:
    directory = Path(args.output_directory); directory = directory if directory.is_absolute() else config.repo_root / directory; directory.mkdir(parents=True, exist_ok=True)
    stem = f"{Path(args.left).stem}_vs_{Path(args.right).stem}"
    (directory / f"{stem}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    (directory / f"{stem}.html").write_text(page("Resource Bundle Comparison", f'<pre class="panel">{json.dumps(payload, ensure_ascii=False, indent=2)}</pre>', data=payload), encoding="utf-8")


def execute(args) -> Any:
    config = load_config(args.config)
    database = config.database_path
    if args.command == "build-index": return IndexBuilder(config).build(rebuild=args.rebuild, refresh=args.refresh, no_cache=args.no_cache).to_dict()
    if args.command == "dashboard": return DashboardService(database).overview()
    if args.command == "assets": return AssetService(database).list(asset_type=args.asset_type, resource_layer=args.resource_layer, review_status=args.review_status)
    if args.command == "asset": return AssetService(database).get(args.asset_id)
    if args.command == "graph":
        payload = GraphService(database).query(view=args.view, root_asset_id=args.root_asset_id, bundle_id=args.bundle_id, review_status=args.review_status, resource_layer=args.resource_layer, asset_type=args.asset_type, quality_severity=args.quality_severity, depth=args.depth, max_nodes=args.max_nodes)
        if args.output:
            output = Path(args.output); output = output if output.is_absolute() else config.repo_root / output
            output.parent.mkdir(parents=True, exist_ok=True); output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        return payload
    if args.command == "impact": return ImpactService(database).inspect(args.asset_id, args.depth)
    if args.command == "reviews": return ReviewService(config.repo_root).list(args.review_queue, status=args.status)
    if args.command == "review-decide": return ReviewService(config.repo_root).decide(args.review_queue, candidate_id=args.candidate_id, decision=args.decision, reviewer=args.reviewer, notes=args.notes, apply=args.apply)
    if args.command == "bundle-validate": return BundleService(config.repo_root).validate(args.resource_config)
    if args.command == "bundle-diff":
        payload = BundleService(config.repo_root).compare(args.left, args.right); _write_bundle_diff(config, args, payload); return payload
    if args.command == "candidate-bundle": return BundleService(config.repo_root).build_candidate(bundle_id=args.bundle_id, output=args.output, approved_only=args.approved_only, require_triples=args.require_triples)
    if args.command == "quality": return QualityService(database).list(severity=args.severity, asset_id=args.asset_id)
    if args.command == "experiments": return ExperimentService(database).lineage(args.run_id)
    if args.command == "export-site":
        output = Path(args.output) if args.output else config.output_directory
        if not output.is_absolute(): output = config.repo_root / output
        result = SiteExporter(database, repo_root=config.repo_root).export(output, max_nodes=args.max_nodes)
        if args.open: webbrowser.open((output / "index.html").resolve().as_uri())
        return {**result, "output_directory": str(output)}
    if args.command == "fingerprints":
        dashboard = DashboardService(database).overview(); return {key: dashboard.get(key) for key in ("index_build_id", "source_tree_sha", "resource_admin_index_sha256", "current_bundle_sha")}
    if args.command == "validate-control-plane":
        connection = connect_database(database); foreign_keys = connection.execute("PRAGMA foreign_keys").fetchone()[0]; journal_mode = connection.execute("PRAGMA journal_mode").fetchone()[0]
        graph = GraphService(database).query(view="bundle", max_nodes=20)
        GraphExporter(database, schema_path=config.repo_root / "schemas/resource_admin_v1/graph.schema.json").validate(graph)
        return {"schema_version": "fireagent-resource-admin-validation-v1", "database_foreign_keys": foreign_keys == 1, "database_journal_mode": str(journal_mode).lower(), "graph_schema_valid": True, "read_only_default": config.safety.read_only_default, "allow_automatic_approval": False, "allow_automatic_rebuild": False, "real_world_execution_allowed": False, "paid_api_used": False}
    if args.command == "interactive": return interactive(config)
    raise ValueError(f"unknown command: {args.command}")


def interactive(config) -> dict[str, Any]:
    menu = """FireAgent Resource Admin Control Panel v1

0. Full resource administration walkthrough
1. Build or refresh resource index
2. Resource overview dashboard
3. Browse resource assets
4. Open resource graph
5. Inspect resource lineage
6. Inspect change impact
7. Review queue summary
8. Apply controlled review decision
9. Validate resource bundle
10. Compare resource bundles
11. Quality issues
12. Experiment lineage
13. Export offline visualization site
14. Show index and source fingerprints
15. Run control-plane validation
16. List available commands
17. Exit"""
    while True:
        print(menu); choice = input("Select: ").strip()
        if choice == "17": return {"status": "exited"}
        try:
            if choice == "1": render(IndexBuilder(config).build(rebuild=True).to_dict())
            elif choice in {"0", "2"}: render(DashboardService(config.database_path).overview())
            elif choice == "3": render(AssetService(config.database_path).list()[:50])
            elif choice in {"4", "5"}: render(GraphService(config.database_path).query(view="all", max_nodes=100), output_format="json")
            elif choice == "6": render(ImpactService(config.database_path).inspect(input("Asset ID: ").strip()))
            elif choice == "7": render(ReviewService(config.repo_root).list("data/processed/static_update/review_queue.jsonl"))
            elif choice == "8": print("Use the review-decide command with explicit --apply, --reviewer and --decision.")
            elif choice == "9": render(BundleService(config.repo_root).validate(input("Resource config: ").strip()))
            elif choice == "10": render(BundleService(config.repo_root).compare(input("Left config: ").strip(), input("Right config: ").strip()))
            elif choice == "11": render(QualityService(config.database_path).list()[:100])
            elif choice == "12": render(ExperimentService(config.database_path).lineage())
            elif choice == "13": render(SiteExporter(config.database_path, repo_root=config.repo_root).export(config.output_directory))
            elif choice == "14": render(DashboardService(config.database_path).overview())
            elif choice == "15": print("Run: python -m fire_agent_demo.resource_admin.cli validate-control-plane")
            elif choice == "16": print(build_parser().format_help())
            else: print("Unknown selection")
        except (OSError, ValueError, KeyError) as exc: print(f"Error: {exc}")


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = build_parser(); args = parser.parse_args(argv)
    try:
        result = execute(args)
        if result is not None: render(result, output_format=getattr(args, "format", "text"))
        return 0
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"resource-admin error: {exc}", file=sys.stderr); return 2
