#!/usr/bin/env python3
"""Transactionally publish validated freeze staging artifacts.

Flow:
  validated source-root
  -> batch preflight (all required sources must exist)
  -> copy each mapping to sibling temp directories
  -> validate all temps before any destination swap
  -> swap all destinations atomically
  -> post-validate all destinations
  -> on any failure roll back the entire batch

Never uses ``rmtree(dest) + copytree(src, dest)`` as the publish path.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (  # noqa: E402
    default_publish_map,
    load_publish_map,
    transactional_publish,
    write_publish_status,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-root",
        type=Path,
        required=True,
        help="Validated staging root containing artifacts to publish.",
    )
    parser.add_argument(
        "--publish-map",
        type=Path,
        default=None,
        help="Optional JSON list of {source, dest} mappings (paths relative to repo root "
        "or absolute). When omitted, uses hardcoded formal publish mappings under source-root.",
    )
    parser.add_argument(
        "--status-out",
        type=Path,
        default=None,
        help="Where to write publish_status JSON (default: <source-root>/publish_status.json).",
    )
    parser.add_argument(
        "--keep-backup",
        action="store_true",
        help="Keep backup directories after successful publish.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolve and print mappings without publishing.",
    )
    args = parser.parse_args()

    source_root = args.source_root
    if not source_root.is_absolute():
        source_root = REPO_ROOT / source_root
    if not source_root.exists():
        print(f"ERROR: source-root does not exist: {source_root}", file=sys.stderr)
        return 2

    if args.publish_map is not None:
        map_path = args.publish_map
        if not map_path.is_absolute():
            map_path = REPO_ROOT / map_path
        payload = json.loads(map_path.read_text(encoding="utf-8"))
        mappings = load_publish_map(payload, root=REPO_ROOT)
    else:
        mappings = default_publish_map(REPO_ROOT, source_root)

    status_path = args.status_out
    if status_path is None:
        status_path = source_root / "publish_status.json"
    elif not status_path.is_absolute():
        status_path = REPO_ROOT / status_path

    if args.dry_run:
        preview = {
            "publish_status": "dry_run",
            "rollback_required": False,
            "published_paths": [],
            "backup_paths_removed": False,
            "post_publish_validation_passed": False,
            "mappings": [
                {
                    "source": str(mapping.source).replace("\\", "/"),
                    "dest": str(mapping.destination).replace("\\", "/"),
                    "required": mapping.required,
                    "source_exists": mapping.source.exists(),
                }
                for mapping in mappings
            ],
        }
        write_publish_status(status_path, preview)
        print(json.dumps(preview, indent=2))
        return 0

    report = transactional_publish(
        mappings,
        remove_backup=not args.keep_backup,
    )
    write_publish_status(status_path, report)
    print(json.dumps(report, indent=2))
    if report["publish_status"] != "passed":
        print(f"ERROR: publish failed; status at {status_path}", file=sys.stderr)
        return 3
    print(f"wrote {status_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
