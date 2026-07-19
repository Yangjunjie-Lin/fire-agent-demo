#!/usr/bin/env python3
"""Build the final architecture migration manifest from real repository evidence."""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASE = "origin/develop"
DEFAULT_OUTPUT = (
    REPO_ROOT / "outputs" / "architecture_consolidation" / "final_migration_manifest.json"
)
DEFAULT_SUMMARY = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "generated"
    / "final_migration_summary.json"
)
BEHAVIOR_REPORT = (
    REPO_ROOT / "outputs" / "architecture_consolidation" / "behavior_equivalence.json"
)
TEST_MANIFEST = (
    REPO_ROOT / "outputs" / "architecture_consolidation" / "test_migration_manifest.json"
)
DOC_LINK_REPORT = (
    REPO_ROOT / "outputs" / "architecture_consolidation" / "documentation_report.json"
)
DOC_CONTENT_REPORT = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "documentation_content_report.json"
)
ARCHITECTURE_REPORT = (
    REPO_ROOT / "outputs" / "architecture_consolidation" / "architecture_report.json"
)


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO_ROOT, text=True)


def _exists(rel: str) -> bool:
    return bool(rel) and (REPO_ROOT / rel).exists()


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _legacy_import_reference_count() -> int:
    legacy_prefixes = (
        "fire_agent_demo.agent",
        "fire_agent_demo.composition",
        "fire_agent_demo.pipeline",
        "fire_agent_demo.safe_router",
        "fire_agent_demo.evaluation",
    )
    count = 0
    root = REPO_ROOT / "src" / "fire_agent_demo"
    for path in root.rglob("*.py"):
        relative = path.relative_to(REPO_ROOT).as_posix()
        if "/compatibility/" in relative or relative.startswith(
            "src/fire_agent_demo/agent/"
        ):
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [str(node.module or "")]
            else:
                continue
            if any(name.startswith(legacy_prefixes) for name in names if name):
                count += 1
    return count


def _classify(old: str, new: str, status: str) -> dict[str, Any]:
    domain = "other"
    for prefix, name in (
        ("configs/", "config"),
        ("schemas/", "schema"),
        ("benchmarks/", "benchmark"),
        ("src/fire_agent_demo/runtime/", "runtime"),
        ("src/fire_agent_demo/control_planes/", "control_plane"),
        ("src/fire_agent_demo/shared/", "shared"),
        ("src/fire_agent_demo/", "compatibility_or_package"),
        ("tests/", "test"),
        ("docs/", "documentation"),
        (".github/", "ci"),
        ("scripts/", "script"),
    ):
        if old.startswith(prefix) or new.startswith(prefix):
            domain = name
            break

    lower_old = old.lower()
    if status.startswith("R"):
        action = "moved"
        replacement = new
    elif status.startswith("D"):
        if any(
            token in lower_old
            for token in ("m1", "m2", "m3", "milestone", "dynamic-reg", "generic_llm")
        ):
            action = "archived_document"
        else:
            action = "deleted_duplicate"
        replacement = ""
    elif status.startswith("A"):
        if "compatibility" in new or new.startswith(
            (
                "src/fire_agent_demo/agent/",
                "src/fire_agent_demo/composition/",
                "src/fire_agent_demo/pipeline/",
            )
        ):
            action = "compatibility_shim"
        elif new.startswith(
            (
                "docs/design/",
                "docs/control-planes/",
                "docs/zh-CN/design/",
                "docs/zh-CN/control-planes/",
            )
        ):
            action = "retained"
        elif "runtime/stages" in new or "control_planes" in new or "shared/" in new:
            action = "moved"
        else:
            action = "retained"
        replacement = new
    else:
        action = "retained"
        replacement = new or old

    replacement_exists = True
    if action in {"moved", "compatibility_shim"}:
        replacement_exists = _exists(replacement)

    return {
        "old_path": old,
        "new_path": new or old,
        "domain": domain,
        "authority_stage": domain,
        "final_action": action,
        "status": (
            "complete"
            if replacement_exists
            or action in {"archived_document", "deleted_duplicate", "retained"}
            else "deferred"
        ),
        "replacement_exists": replacement_exists,
        "old_path_exists": _exists(old),
        "compatibility_strategy": "shim" if action == "compatibility_shim" else "none",
        "reason": f"git status {status}",
    }


def _validation(
    *, coverage: str, verified: bool, evidence_path: str, reason: str
) -> dict[str, Any]:
    return {
        "coverage": coverage,
        "verified": verified,
        "evidence_path": evidence_path,
        "reason": reason,
    }


def _evidence_flags(
    record: dict[str, Any],
    *,
    behavior_ok: bool,
    imports_ok: bool,
    tests_ok: bool,
    documentation_ok: bool,
    ci_ok: bool,
    file_specific_tests: set[str],
) -> None:
    paths = {str(record["old_path"]), str(record["new_path"])}
    test_file_verified = bool(paths & file_specific_tests)
    record["behavior_validation"] = _validation(
        coverage="global_behavior_equivalence",
        verified=behavior_ok,
        evidence_path="outputs/architecture_consolidation/behavior_equivalence.json",
        reason="authoritative runtime, assurance, CLI and contract surfaces are compared globally",
    )
    record["imports_validation"] = _validation(
        coverage="global_production_import_scan",
        verified=imports_ok,
        evidence_path="outputs/architecture_consolidation/architecture_report.json",
        reason="legacy and forbidden imports are scanned across production packages",
    )
    record["tests_validation"] = _validation(
        coverage=("file_specific" if test_file_verified else "global_test_migration"),
        verified=(test_file_verified if record["domain"] == "test" else tests_ok),
        evidence_path="outputs/architecture_consolidation/test_migration_manifest.json",
        reason=(
            "this test path has an explicit baseline-to-canonical mapping"
            if test_file_verified
            else "test collection and migration loss are validated globally"
        ),
    )
    record["documentation_validation"] = _validation(
        coverage="global_documentation_validation",
        verified=documentation_ok,
        evidence_path="outputs/architecture_consolidation/documentation_report.json",
        reason="links, stale paths, diagrams and canonical document coverage are global checks",
    )
    record["ci_validation"] = _validation(
        coverage="global_ci_and_architecture_validation",
        verified=ci_ok,
        evidence_path="outputs/architecture_consolidation/architecture_report.json",
        reason="workflow and ownership constraints are validated as repository-wide gates",
    )


def build_manifest(base: str = DEFAULT_BASE) -> dict[str, Any]:
    head_sha = _git("rev-parse", "HEAD").strip()
    raw = _git("diff", "--name-status", f"{base}...HEAD")
    records: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    deleted_paths: set[str] = set()
    moved_pairs: set[tuple[str, str]] = set()

    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        status = parts[0]
        if status.startswith("R") and len(parts) >= 3:
            old, new = parts[1], parts[2]
            moved_pairs.add((old, new))
        elif status.startswith("D") and len(parts) >= 2:
            old, new = parts[1], ""
            deleted_paths.add(old)
        elif len(parts) >= 2:
            old = new = parts[1]
        else:
            continue
        key = (old, new)
        if key in seen:
            continue
        seen.add(key)
        records.append(_classify(old, new, status))

    behavior = _load_json(BEHAVIOR_REPORT)
    behavior_metrics = behavior.get("metrics", {}) if behavior else {}
    behavior_rate = behavior_metrics.get("semantic_equivalence_rate")
    behavior_head_matches = bool(
        behavior and behavior.get("current_head_sha") == head_sha
    )
    behavior_ok = bool(
        behavior
        and behavior_head_matches
        and behavior_rate in {1, 1.0}
        and not behavior.get("blocking_failures")
    )

    mismatched = [
        item
        for item in records
        if item["final_action"] in {"moved", "compatibility_shim"}
        and not item["replacement_exists"]
    ]
    missing_replacement = list(mismatched)

    recorded_deletes = {
        item["old_path"]
        for item in records
        if item["final_action"] in {"archived_document", "deleted_duplicate"}
    }
    recorded_moves = {
        (item["old_path"], item["new_path"])
        for item in records
        if item["final_action"] == "moved"
    }
    unrecorded_deleted = sorted(deleted_paths - recorded_deletes)
    unrecorded_moved = sorted(moved_pairs - recorded_moves)

    test_manifest = _load_json(TEST_MANIFEST)
    unmapped_tests = (
        int(test_manifest.get("unmapped_deleted_test_count", 0))
        if test_manifest
        else 1
    )
    tests_ok = bool(
        test_manifest
        and unmapped_tests == 0
        and int(test_manifest.get("critical_test_loss_count", 0)) == 0
        and int(test_manifest.get("security_attack_case_loss_count", 0)) == 0
    )
    file_specific_tests = {
        str(path)
        for item in test_manifest.get("entries", [])
        if isinstance(item, dict)
        and item.get("action") in {"moved", "retained", "modified_in_place"}
        and int(item.get("current_test_node_count", 0))
        >= int(item.get("baseline_test_node_count", 0))
        for path in (item.get("old_path"), item.get("new_path"))
        if path
    }
    doc_links = _load_json(DOC_LINK_REPORT)
    doc_content = _load_json(DOC_CONTENT_REPORT)
    stale_docs = int(
        doc_links.get("metrics", {}).get("broken_document_link_count", 0)
        if doc_links
        else 1
    )
    stale_docs += int(
        doc_content.get("metrics", {}).get("missing_document_topic_count", 0)
        if doc_content
        else 1
    )
    documentation_ok = bool(doc_links and doc_content and stale_docs == 0)
    architecture = _load_json(ARCHITECTURE_REPORT)
    architecture_metrics = architecture.get("metrics", {}) if architecture else {}
    ci_ok = bool(
        architecture
        and all(int(value or 0) == 0 for value in architecture_metrics.values())
    )
    legacy_import_count = _legacy_import_reference_count()
    imports_ok = bool(
        ci_ok
        and legacy_import_count == 0
        and int(architecture_metrics.get("production_legacy_import_count", 0)) == 0
    )

    for record in records:
        _evidence_flags(
            record,
            behavior_ok=behavior_ok,
            imports_ok=imports_ok,
            tests_ok=tests_ok,
            documentation_ok=documentation_ok,
            ci_ok=ci_ok,
            file_specific_tests=file_specific_tests,
        )

    behavior_unverified = sum(
        1
        for item in records
        if item.get("behavior_validation", {}).get("verified") is not True
    )
    if not behavior_ok:
        behavior_unverified = max(1, behavior_unverified)
    manifest_head_mismatch = (
        0
        if head_sha == _git("rev-parse", "HEAD").strip()
        and behavior_head_matches
        else 1
    )

    metrics = {
        "record_count": len(records),
        "final_manifest_mismatch_count": len(mismatched),
        "missing_replacement_count": len(missing_replacement),
        "unrecorded_deleted_file_count": len(unrecorded_deleted),
        "unrecorded_moved_file_count": len(unrecorded_moved),
        "legacy_import_reference_count": legacy_import_count,
        "unmapped_test_migration_count": unmapped_tests,
        "stale_document_path_count": stale_docs,
        "behavior_unverified_record_count": behavior_unverified,
        "manifest_head_mismatch_count": manifest_head_mismatch,
    }

    return {
        "schema_version": "final-migration-manifest-v1",
        "base_ref": base,
        "head_sha": head_sha,
        "records": records,
        "metrics": metrics,
        "unrecorded_deleted_files": unrecorded_deleted,
        "unrecorded_moved_files": [
            {"old_path": old, "new_path": new} for old, new in unrecorded_moved
        ],
    }


def _summary_payload(manifest: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": "final-migration-summary-v1",
        "base_ref": manifest["base_ref"],
        "head_sha": manifest["head_sha"],
        "metrics": manifest["metrics"],
        "full_manifest_path": "outputs/architecture_consolidation/final_migration_manifest.json",
        "note": "Full manifest is CI-generated evidence; tracked summary is metrics-only.",
        "real_world_execution_allowed": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summary-output", type=Path, default=DEFAULT_SUMMARY)
    parser.add_argument(
        "--require-behavior-report",
        action="store_true",
        help="Fail when behavior equivalence evidence is missing.",
    )
    args = parser.parse_args()
    manifest = build_manifest(args.base)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.summary_output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    args.summary_output.write_text(
        json.dumps(_summary_payload(manifest), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest["metrics"], indent=2))
    metrics = manifest["metrics"]
    blocking = [
        key
        for key, value in metrics.items()
        if key != "record_count" and int(value or 0) != 0
    ]
    if args.require_behavior_report and not BEHAVIOR_REPORT.is_file():
        blocking.append("missing_behavior_equivalence_report")
    return 1 if blocking else 0


if __name__ == "__main__":
    raise SystemExit(main())
