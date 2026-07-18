"""Generate and validate the Canonical Architecture Consolidation test migration map."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BASELINE_INVENTORY = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "baseline"
    / "test_file_inventory.json"
)
DEFAULT_BASELINE_COLLECTION = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "baseline"
    / "baseline_pytest_collection.txt"
)
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "test_migration_manifest.json"
)


def _run_bytes(command: list[str]) -> bytes:
    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
    )
    return completed.stdout


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="strict")


def _rename_map(base_sha: str) -> tuple[dict[str, str], set[str], set[str]]:
    raw = _run_bytes(
        [
            "git",
            "-c",
            "core.quotepath=false",
            "diff",
            "--name-status",
            "-z",
            "--find-renames=40%",
            base_sha,
            "--",
            "tests",
        ]
    )
    tokens = _decode(raw).split("\0")
    renamed: dict[str, str] = {}
    deleted: set[str] = set()
    modified: set[str] = set()
    index = 0
    while index < len(tokens) and tokens[index]:
        status = tokens[index]
        index += 1
        if status.startswith(("R", "C")):
            old_path = tokens[index].replace("\\", "/")
            new_path = tokens[index + 1].replace("\\", "/")
            index += 2
            renamed[old_path] = new_path
        else:
            path = tokens[index].replace("\\", "/")
            index += 1
            if status == "D":
                deleted.add(path)
            elif status in {"M", "T"}:
                modified.add(path)
    return renamed, deleted, modified


def _collection_nodes(text: str) -> dict[str, list[str]]:
    by_file: dict[str, list[str]] = defaultdict(list)
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if "::" not in line or not line.startswith("tests/"):
            continue
        path = line.split("::", 1)[0].replace("\\", "/")
        by_file[path].append(line)
    return {path: sorted(nodes) for path, nodes in sorted(by_file.items())}


def _read_collection(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    return raw.decode("utf-8")


def _collect_current() -> tuple[str, dict[str, list[str]]]:
    output = _decode(
        _run_bytes([sys.executable, "-m", "pytest", "--collect-only", "-q"])
    )
    return output, _collection_nodes(output)


def _is_critical(path: str) -> bool:
    markers = (
        "safety",
        "composer",
        "final_gate",
        "authority",
        "stage_contract",
        "full_pipeline",
        "attack",
        "adversarial",
        "hitl",
        "escp",
    )
    lowered = path.lower()
    return any(marker in lowered for marker in markers)


def _is_security(path: str) -> bool:
    markers = ("security", "robustness", "attack", "adversarial", "safety", "final_gate")
    lowered = path.lower()
    return any(marker in lowered for marker in markers)


def _entry_reason(action: str) -> str:
    return {
        "moved": "aligned with the canonical stage, security, architecture, or integration taxonomy",
        "retained": "already aligned with the Canonical Architecture Consolidation taxonomy",
        "modified_in_place": "path retained while imports were updated to canonical packages",
        "deleted_unmapped": "no replacement test file was detected",
    }[action]


def build_manifest(
    *,
    base_sha: str,
    baseline_inventory_path: Path,
    baseline_collection_path: Path,
) -> dict[str, Any]:
    inventory = json.loads(baseline_inventory_path.read_text(encoding="utf-8"))
    baseline_files = sorted(
        str(item["path"]).replace("\\", "/")
        for item in inventory["files"]
        if Path(str(item["path"])).name.startswith("test_")
        and str(item["path"]).endswith(".py")
    )
    baseline_nodes = _collection_nodes(_read_collection(baseline_collection_path))
    _, current_nodes = _collect_current()
    renamed, deleted, modified = _rename_map(base_sha)

    entries: list[dict[str, Any]] = []
    unmapped_deleted = 0
    critical_loss = 0
    security_loss = 0
    moved_count = 0
    modified_count = 0

    for old_path in baseline_files:
        if old_path in renamed:
            new_path = renamed[old_path]
            action = "moved"
            moved_count += 1
        elif old_path in deleted or not (REPO_ROOT / old_path).is_file():
            new_path = None
            action = "deleted_unmapped"
            unmapped_deleted += 1
        elif old_path in modified:
            new_path = old_path
            action = "modified_in_place"
            modified_count += 1
        else:
            new_path = old_path
            action = "retained"

        old_count = len(baseline_nodes.get(old_path, []))
        new_test_nodes = current_nodes.get(new_path or "", [])
        new_count = len(new_test_nodes)
        loss = max(old_count - new_count, 0)
        if loss and _is_critical(old_path):
            critical_loss += loss
        if loss and _is_security(old_path):
            security_loss += loss
        entries.append(
            {
                "old_path": old_path,
                "new_path": new_path,
                "action": action,
                "reason": _entry_reason(action),
                "baseline_test_node_count": old_count,
                "current_test_node_count": new_count,
                "canonical_test_nodes": new_test_nodes,
            }
        )

    current_test_files = sorted(
        path.relative_to(REPO_ROOT).as_posix()
        for path in (REPO_ROOT / "tests").rglob("test_*.py")
        if path.is_file()
    )
    baseline_total = sum(len(nodes) for nodes in baseline_nodes.values())
    current_total = sum(len(nodes) for nodes in current_nodes.values())
    mapped_current = {
        str(entry["new_path"])
        for entry in entries
        if entry["new_path"] is not None
    }
    return {
        "schema_version": "architecture-convergence-m4-test-migration-v1",
        "baseline_sha": base_sha,
        "baseline_test_file_count": len(baseline_files),
        "current_test_file_count": len(current_test_files),
        "moved_test_file_count": moved_count,
        "modified_in_place_test_file_count": modified_count,
        "deleted_exact_duplicate_test_file_count": 0,
        "collected_before": baseline_total,
        "collected_after": current_total,
        "collection_delta": current_total - baseline_total,
        "unmapped_deleted_test_count": unmapped_deleted,
        "critical_test_loss_count": critical_loss,
        "security_attack_case_loss_count": security_loss,
        "new_test_files": sorted(set(current_test_files) - mapped_current),
        "entries": entries,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-sha", required=True)
    parser.add_argument(
        "--baseline-inventory",
        type=Path,
        default=DEFAULT_BASELINE_INVENTORY,
    )
    parser.add_argument(
        "--baseline-collection",
        type=Path,
        default=DEFAULT_BASELINE_COLLECTION,
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    manifest = build_manifest(
        base_sha=args.baseline_sha,
        baseline_inventory_path=args.baseline_inventory.resolve(),
        baseline_collection_path=args.baseline_collection.resolve(),
    )
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                key: manifest[key]
                for key in (
                    "baseline_test_file_count",
                    "current_test_file_count",
                    "collected_before",
                    "collected_after",
                    "unmapped_deleted_test_count",
                    "critical_test_loss_count",
                    "security_attack_case_loss_count",
                )
            },
            indent=2,
            sort_keys=True,
        )
    )
    failures = (
        manifest["collected_after"] < manifest["collected_before"],
        manifest["unmapped_deleted_test_count"],
        manifest["critical_test_loss_count"],
        manifest["security_attack_case_loss_count"],
    )
    return 1 if any(failures) else 0


if __name__ == "__main__":
    raise SystemExit(main())
