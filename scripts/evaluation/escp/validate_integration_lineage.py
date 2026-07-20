from __future__ import annotations

import argparse
import json
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.control_planes.evaluation.escp.integration_lineage import (
    integration_lineage_sha256,
    load_integration_lineage,
    validate_integration_lineage,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--lineage",
        default="configs/escp/integration_lineage_v1.json",
    )
    args = parser.parse_args()
    path = Path(args.lineage)
    if not path.is_absolute():
        path = ROOT / path
    try:
        payload = load_integration_lineage(path)
        errors = validate_integration_lineage(payload)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        errors = [f"lineage_load_failed:{type(exc).__name__}"]
        payload = {}
    result = {
        "valid": not errors,
        "errors": errors,
        "schema_version": payload.get("schema_version"),
        "integration_base_sha": payload.get("integration_base_sha"),
        "completion_source_sha": payload.get("completion_source_sha"),
        "integration_lineage_sha256": (
            integration_lineage_sha256(path) if path.is_file() else None
        ),
        "remote_branch_lookup_required": False,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not errors else 1


raise SystemExit(main())
