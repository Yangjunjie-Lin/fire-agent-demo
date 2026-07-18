from __future__ import annotations

import argparse
import json
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.control_planes.evaluation.escp.manifest import validate_manifest_traceability


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument(
        "--integration-lineage",
        default="configs/escp/integration_lineage_v1.json",
    )
    args = parser.parse_args()
    junit = Path(args.junit) if Path(args.junit).is_absolute() else ROOT / args.junit
    manifest_path = Path(args.manifest) if Path(args.manifest).is_absolute() else ROOT / args.manifest
    lineage_path = Path(args.integration_lineage)
    if not lineage_path.is_absolute():
        lineage_path = ROOT / lineage_path
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    errors = validate_manifest_traceability(
        manifest,
        junit_path=junit,
        integration_lineage_path=lineage_path,
        require_clean=manifest.get("repository_state") == "clean",
    )
    if manifest.get("tested_commit_sha") != args.source_commit.lower():
        errors.append("manifest_source_commit_mismatch")
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, indent=2))
        return 1
    print(json.dumps({"valid": True, "tested_commit_sha": manifest["tested_commit_sha"], "junit_sha256": manifest["junit"]["artifact_sha256"]}, indent=2))
    return 0


raise SystemExit(main())
