from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "research_artifacts"
    / "merge_readiness_v1"
    / "runs"
    / "formal-merge-readiness-20260723-v1"
)
ROOTS = {
    "original_checkpoint": REPO_ROOT
    / "research_artifacts"
    / "deepeval_system_comparison_v1"
    / "releases"
    / "real-v1-20260722T043500Z",
    "blocked_successor": REPO_ROOT
    / "research_artifacts"
    / "deepeval_system_comparison_v1"
    / "releases"
    / "real-v1-20260722T043500Z-completed",
    "expert_package": REPO_ROOT / "expert_validation" / "v1",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inventory(root: Path) -> list[dict[str, Any]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(item for item in root.rglob("*") if item.is_file())
    ]


def tree_sha256(rows: list[dict[str, Any]]) -> str:
    canonical = "\n".join(f"{row['path']}\t{row['sha256']}\t{row['bytes']}" for row in rows)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Freeze pre-run formal completion checkpoint inputs.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--created-at", default="2026-07-23T00:00:00Z")
    args = parser.parse_args()

    missing = [name for name, root in ROOTS.items() if not root.is_dir()]
    if missing:
        raise SystemExit(f"Missing required roots: {', '.join(missing)}")

    inventories = {name: inventory(root) for name, root in ROOTS.items()}
    write_json(
        args.output_dir / "checkpoint_tree_inventory_before.json",
        {
            "schema_version": "formal-completion-checkpoint-inventory-v1",
            "created_at": args.created_at,
            "roots": {
                name: {"repository_path": root.relative_to(REPO_ROOT).as_posix(), "files": rows}
                for (name, root), rows in zip(ROOTS.items(), inventories.values(), strict=True)
            },
        },
    )
    write_json(
        args.output_dir / "checkpoint_tree_checksums_before.json",
        {
            "schema_version": "formal-completion-checkpoint-checksums-v1",
            "created_at": args.created_at,
            "roots": {
                name: {"file_count": len(rows), "tree_sha256": tree_sha256(rows)}
                for name, rows in inventories.items()
            },
        },
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
