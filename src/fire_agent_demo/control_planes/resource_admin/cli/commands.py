from __future__ import annotations

import json
import os
import sys
import webbrowser
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_admin.cli.parser import build_parser
from fire_agent_demo.control_planes.resource_admin.cli.renderer import render
from fire_agent_demo.control_planes.resource_admin.config import load_config
from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder
from fire_agent_demo.control_planes.resource_admin.services import AssetService, BundleService, DashboardService, ExperimentService, GraphService, ImpactService, QualityService, ReviewService, ValidationService
from fire_agent_demo.control_planes.resource_admin.visualization.dashboard_exporter import SiteExporter
from fire_agent_demo.control_planes.resource_admin.visualization.graph_exporter import GraphExporter
from fire_agent_demo.control_planes.resource_admin.visualization.html_builder import page


def _review_service(config) -> ReviewService:
    return ReviewService(
        config.repo_root,
        allowed_review_queue_paths=config.sources.review_queue_paths,
        write_allowed=config.safety.allow_review_queue_write,
    )


def _write_bundle_diff(config, args, payload: dict[str, Any]) -> None:
    directory = Path(args.output_directory); directory = directory if directory.is_absolute() else config.repo_root / directory; directory.mkdir(parents=True, exist_ok=True)
    stem = f"{Path(args.left).stem}_vs_{Path(args.right).stem}"
    (directory / f"{stem}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
    (directory / f"{stem}.html").write_text(page("Resource Bundle Comparison", f'<pre class="panel">{json.dumps(payload, ensure_ascii=False, indent=2)}</pre>', data=payload), encoding="utf-8")


def _browser_open_allowed() -> bool:
    if os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
        return False
    if os.name != "nt" and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return False
    return True


def execute(args) -> Any:
    config = load_config(args.config)
    database = config.database_path
    if args.command == "build-index": return IndexBuilder(config).build(rebuild=args.rebuild, refresh=args.refresh, no_cache=args.no_cache).to_dict()
    if args.command == "dashboard": return DashboardService(database).overview()
    if args.command == "assets": return AssetService(database).list(asset_type=args.asset_type, resource_layer=args.resource_layer, review_status=args.review_status)
    if args.command == "asset": return AssetService(database).get(args.asset_id)
    if args.command == "graph":
        payload = GraphService(database).query(view=args.view, root_asset_id=args.root_asset_id, bundle_id=args.bundle_id, review_status=args.review_status, resource_layer=args.resource_layer, asset_type=args.asset_type, quality_severity=args.quality_severity, depth=args.depth if args.depth is not None else config.visualization.graph_depth_default, max_nodes=args.max_nodes if args.max_nodes is not None else config.visualization.graph_max_nodes_default)
        if args.output:
            output = Path(args.output); output = output if output.is_absolute() else config.repo_root / output
            output.parent.mkdir(parents=True, exist_ok=True); output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        return payload
    if args.command == "impact": return ImpactService(database).inspect(args.asset_id, args.depth)
    if args.command == "reviews": return _review_service(config).list(args.review_queue, status=args.status)
    if args.command == "review-decide": return _review_service(config).decide(args.review_queue, candidate_id=args.candidate_id, decision=args.decision, reviewer=args.reviewer, notes=args.notes, apply=args.apply)
    if args.command == "bundle-validate": return BundleService(config.repo_root).validate(args.resource_config)
    if args.command == "bundle-diff":
        payload = BundleService(config.repo_root).compare(args.left, args.right); _write_bundle_diff(config, args, payload); return payload
    if args.command == "candidate-bundle": return BundleService(config.repo_root).build_candidate(bundle_id=args.bundle_id, output=args.output, approved_only=args.approved_only, require_triples=args.require_triples)
    if args.command == "quality": return QualityService(database).report(severity=args.severity, asset_id=args.asset_id)
    if args.command == "experiments": return ExperimentService(database).lineage(args.run_id, execution_class=args.execution_class, formal_only=args.formal_only)
    if args.command == "export-site":
        output = Path(args.output) if args.output else config.output_directory
        if not output.is_absolute(): output = config.repo_root / output
        max_nodes = args.max_nodes if args.max_nodes is not None else config.visualization.graph_max_nodes_default
        result = SiteExporter(database, repo_root=config.repo_root).export(output, max_nodes=max_nodes)
        requested_open = config.visualization.open_browser_after_export if args.open is None else args.open
        browser_attempted = bool(requested_open and _browser_open_allowed())
        browser_opened = False
        if browser_attempted:
            try:
                browser_opened = bool(webbrowser.open((output / "index.html").resolve().as_uri()))
            except (OSError, webbrowser.Error):
                browser_opened = False
        return {**result, "output_directory": str(output), "browser_open_attempted": browser_attempted, "browser_opened": browser_opened}
    if args.command == "fingerprints":
        dashboard = DashboardService(database).overview(); return {key: dashboard.get(key) for key in ("index_build_id", "source_tree_sha", "resource_admin_index_sha256", "current_bundle_sha")}
    if args.command == "validate-control-plane":
        return ValidationService(database, repo_root=config.repo_root).run()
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
            elif choice == "0": render(_walkthrough(config), output_format="json")
            elif choice == "2": render(DashboardService(config.database_path).overview())
            elif choice == "3": render(AssetService(config.database_path).list()[:50])
            elif choice == "4": render(GraphService(config.database_path).query(view="all", max_nodes=config.visualization.graph_max_nodes_default), output_format="json")
            elif choice == "5": render(GraphService(config.database_path).query(view="lineage", root_asset_id=input("Asset ID: ").strip(), depth=config.visualization.graph_depth_default, max_nodes=config.visualization.graph_max_nodes_default), output_format="json")
            elif choice == "6": render(ImpactService(config.database_path).inspect(input("Asset ID: ").strip()))
            elif choice == "7": render(_review_service(config).list(config.sources.review_queue_paths[0]))
            elif choice == "8":
                candidate_id = input("Candidate ID: ").strip()
                decision = input("Decision (approved/rejected/needs_revision): ").strip()
                reviewer = input("Reviewer: ").strip()
                notes = input("Notes: ").strip()
                apply = input("Apply write? [y/N]: ").strip().lower() in {"y", "yes"}
                print("Mode: APPLY" if apply else "Mode: DRY-RUN (no file changes)")
                render(_review_service(config).decide(config.sources.review_queue_paths[0], candidate_id=candidate_id, decision=decision, reviewer=reviewer, notes=notes, apply=apply))
            elif choice == "9": render(BundleService(config.repo_root).validate(input("Resource config: ").strip()))
            elif choice == "10": render(BundleService(config.repo_root).compare(input("Left config: ").strip(), input("Right config: ").strip()))
            elif choice == "11": render(QualityService(config.database_path).report())
            elif choice == "12": render(ExperimentService(config.database_path).lineage())
            elif choice == "13": render(SiteExporter(config.database_path, repo_root=config.repo_root).export(config.output_directory))
            elif choice == "14": render(DashboardService(config.database_path).overview())
            elif choice == "15": render(ValidationService(config.database_path, repo_root=config.repo_root).run(), output_format="json")
            elif choice == "16": print(build_parser().format_help())
            else: print("Unknown selection")
        except (OSError, ValueError, KeyError) as exc: print(f"Error: {exc}")


def _walkthrough(config) -> dict[str, Any]:
    dashboard = DashboardService(config.database_path).overview()
    bundles = []
    for pattern in config.sources.resource_bundle_configs:
        for path in sorted(config.repo_root.glob(pattern)):
            bundles.append(BundleService(config.repo_root).validate(path))
    review_summary = _review_service(config).list(config.sources.review_queue_paths[0])
    experiments = ExperimentService(config.database_path).lineage()
    graph = GraphService(config.database_path).query(
        view="all", max_nodes=config.visualization.graph_max_nodes_default
    )
    return {
        "mode": "read_only_walkthrough",
        "index_status": {key: dashboard[key] for key in ("index_build_id", "source_tree_sha", "resource_admin_index_sha256")},
        "dashboard": dashboard,
        "quality_summary": dashboard["quality_severity_counts"],
        "bundle_validation_summary": [{key: item.get(key) for key in ("bundle_id", "valid_for_development", "formal_eligibility", "blocking_errors")} for item in bundles],
        "review_summary": {"count": len(review_summary), "pending": sum(item.get("status") == "pending" for item in review_summary)},
        "experiment_summary": {key: experiments[key] for key in ("experiment_count", "formal_experiment_count", "development_experiment_count", "unknown_experiment_count")},
        "graph_export_result": {"written": False, "view": graph["view"], "node_count": graph["summary"]["node_count"], "sha256": graph["resource_admin_graph_sha256"]},
        "safety_boundary": {"review_write_allowed": config.safety.allow_review_queue_write, "automatic_approval": False, "automatic_rebuild": False, "real_world_execution_allowed": False},
    }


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
