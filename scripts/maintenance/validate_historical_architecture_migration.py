#!/usr/bin/env python3
"""Historical Architecture Migration Gate.

Validates the Canonical Architecture Consolidation migration itself against
the frozen pre-migration inventory/collection evidence.

This gate must NOT run on ordinary feature PRs. Prefer the dedicated
workflow_dispatch workflow, or invoke this script explicitly when
re-validating the historical architecture migration.

For ordinary feature PRs use:
  scripts/maintenance/check_current_test_regression.py
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts.maintenance.generate_test_consolidation_manifest import (  # noqa: E402
    DEFAULT_BASELINE_COLLECTION,
    DEFAULT_BASELINE_INVENTORY,
    DEFAULT_OUTPUT,
    build_manifest,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--architecture-migration-base-sha",
        required=True,
        help="Original architecture migration base SHA (not origin/develop merge-base).",
    )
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
    args = parser.parse_args(argv)

    print(
        "HISTORICAL_ARCHITECTURE_MIGRATION_GATE: "
        "not for ordinary feature PRs; use check_current_test_regression.py instead.",
        file=sys.stderr,
    )
    manifest = build_manifest(
        base_sha=args.architecture_migration_base_sha,
        baseline_inventory_path=args.baseline_inventory.resolve(),
        baseline_collection_path=args.baseline_collection.resolve(),
    )
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    import json

    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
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
