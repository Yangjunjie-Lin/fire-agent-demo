from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder
from fire_agent_demo.control_planes.resource_admin.indexing.path_policy import (
    is_resource_admin_generated_output,
)
from fire_agent_demo.control_planes.resource_admin.services.graph_service import GraphService
from fire_agent_demo.control_planes.resource_admin.storage.database import connect_database
from fire_agent_demo.control_planes.resource_admin.storage.repository import ResourceAdminRepository


SELF_REPORT = "artifacts/resource_admin_v1/reports/control_plane_freeze_status.md"
EXTERNAL_REPORT = "artifacts/fireagent_bench_v1/reports/benchmark_freeze_status.md"


def _copy_control_plane(mini_control_plane, tmp_path):
    root = tmp_path / "repo"
    shutil.copytree(mini_control_plane["root"], root)
    config = replace(mini_control_plane["config"], repo_root=root, source_path=None)
    return root, config


def _write_freeze_report(path: Path, *, status: str = "passed") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            (
                "# Benchmark Freeze",
                "",
                "Validated source HEAD: `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa`",
                "Resource Bundle ID: `mini_bundle_v1`",
                "Resource Bundle SHA: `bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb`",
                "Run ID: `run_1`",
                f"Formal Freeze Status: {status}",
                "",
            )
        ),
        encoding="utf-8",
    )


def _graph_shas(database_path: Path) -> dict[str, str]:
    service = GraphService(database_path)
    return {
        view: service.query(view=view, max_nodes=10_000)[
            "resource_admin_graph_sha256"
        ]
        for view in ("all", "quality", "experiment")
    }


def _assets(database_path: Path) -> list[dict]:
    connection = connect_database(database_path)
    try:
        return ResourceAdminRepository(connection).list_assets()
    finally:
        connection.close()


def test_self_report_is_excluded_from_fingerprints_and_freeze_assets(
    mini_control_plane, tmp_path
):
    root, config = _copy_control_plane(mini_control_plane, tmp_path)
    report = root / SELF_REPORT
    _write_freeze_report(report)

    result = IndexBuilder(config).build(rebuild=True)

    assert SELF_REPORT not in result.source_fingerprints
    self_assets = [item for item in _assets(config.database_path) if item["source_path"] == SELF_REPORT]
    assert not any(
        item["asset_type"] in {"evaluation_report", "freeze_snapshot"}
        for item in self_assets
    )


def test_self_report_mutation_preserves_source_index_and_graph_shas(
    mini_control_plane, tmp_path
):
    root, config = _copy_control_plane(mini_control_plane, tmp_path)
    report = root / SELF_REPORT
    _write_freeze_report(report)
    initial = IndexBuilder(config).build(rebuild=True)
    initial_graphs = _graph_shas(config.database_path)

    report.write_text(
        report.read_text(encoding="utf-8") + "Report-only mutation.\n",
        encoding="utf-8",
    )
    refreshed = IndexBuilder(config).build(refresh=True)

    assert refreshed.build_mode == "refresh_no_changes"
    assert refreshed.source_tree_sha == initial.source_tree_sha
    assert refreshed.resource_admin_index_sha256 == initial.resource_admin_index_sha256
    assert _graph_shas(config.database_path) == initial_graphs


def test_external_freeze_is_indexed_and_mutation_refreshes_projection(
    mini_control_plane, tmp_path
):
    root, config = _copy_control_plane(mini_control_plane, tmp_path)
    report = root / EXTERNAL_REPORT
    _write_freeze_report(report)

    initial = IndexBuilder(config).build(rebuild=True)
    initial_assets = _assets(config.database_path)
    initial_freeze = next(
        item
        for item in initial_assets
        if item["source_path"] == EXTERNAL_REPORT
        and item["asset_type"] == "freeze_snapshot"
    )
    initial_graphs = _graph_shas(config.database_path)
    connection = connect_database(config.database_path)
    try:
        relations = ResourceAdminRepository(connection).list_relations(
            asset_id=initial_freeze["asset_id"]
        )
    finally:
        connection.close()

    assert EXTERNAL_REPORT in initial.source_fingerprints
    assert any(
        item["source_path"] == EXTERNAL_REPORT
        and item["asset_type"] == "evaluation_report"
        for item in initial_assets
    )
    assert {
        item["target_asset_id"]
        for item in relations
        if item["relation_type"] == "FREEZES"
    } == {"mini_bundle_v1", "run_1"}

    _write_freeze_report(report, status="completed")
    refreshed = IndexBuilder(config).build(refresh=True)
    refreshed_freeze = next(
        item
        for item in _assets(config.database_path)
        if item["source_path"] == EXTERNAL_REPORT
        and item["asset_type"] == "freeze_snapshot"
    )
    refreshed_graphs = _graph_shas(config.database_path)

    assert refreshed.build_mode == "full_deterministic_refresh"
    assert refreshed.source_tree_sha != initial.source_tree_sha
    assert refreshed_freeze["content_fingerprint"] != initial_freeze["content_fingerprint"]
    assert refreshed_graphs["all"] != initial_graphs["all"]
    assert refreshed_graphs["experiment"] != initial_graphs["experiment"]


def test_outputs_resource_admin_tree_is_excluded_from_all_fingerprints(
    mini_control_plane, tmp_path
):
    root, config = _copy_control_plane(mini_control_plane, tmp_path)
    relative_paths = (
        "outputs/resource_admin/index/resource_admin.sqlite3",
        "outputs/resource_admin/site/graph.html",
        "outputs/resource_admin/site/data/graphs/all.json",
        "outputs/resource_admin/audit/review_actions.jsonl",
        "outputs/resource_admin/backups/review_queue.backup.jsonl",
        "outputs/resource_admin/candidate_bundles/test.yaml",
    )
    paths = []
    for relative_path in relative_paths:
        path = root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("generated output\n", encoding="utf-8")
        paths.append(path)

    fingerprints = IndexBuilder(config)._fingerprints(
        [], paths, [], [], [], []
    )

    assert all(
        is_resource_admin_generated_output(path, repo_root=root) for path in paths
    )
    assert not set(relative_paths) & fingerprints.keys()


def test_path_policy_does_not_exclude_other_module_outputs(tmp_path):
    allowed = (
        "artifacts/fireagent_bench_v1/reports/benchmark_freeze_status.md",
        "artifacts/other_module/reports/module_freeze.md",
        "outputs/freeze_demo/report.md",
        "outputs/resource_experiments/run_1/experiment_manifest.json",
    )

    assert not any(
        is_resource_admin_generated_output(tmp_path / path, repo_root=tmp_path)
        for path in allowed
    )
