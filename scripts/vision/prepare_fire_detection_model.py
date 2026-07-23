#!/usr/bin/env python3
"""Fingerprint a user-provided local detector and write a model manifest.

This command never downloads a model. It does not copy weights into the
repository and it does not accept an unknown hash or license as verified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Prepare a local fire detector manifest"
    )
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--model-id", default="dfire_yolov8n")
    parser.add_argument(
        "--source-repository", default="AlimTleuliyev/wildfire-detection"
    )
    parser.add_argument(
        "--source-revision", default="a44e1ecdb84b06bda145b1c3ad53854046fe14dd"
    )
    parser.add_argument("--expected-sha256", default=None)
    parser.add_argument("--license-status", default="unverified")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    path = args.weights.resolve()
    if not path.is_file():
        print("ERROR: local weights file does not exist", file=sys.stderr)
        return 2
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if args.expected_sha256 and digest.lower() != args.expected_sha256.lower():
        print(
            "ERROR: local weights SHA-256 does not match --expected-sha256",
            file=sys.stderr,
        )
        return 2
    if args.license_status.lower() not in {"unverified", "research_local_only"}:
        print(
            "WARNING: checkpoint redistribution license is not verified; manifest remains research_local_only",
            file=sys.stderr,
        )
    manifest = {
        "schema_version": "fireagent.vision_model_manifest.v1",
        "model_id": args.model_id,
        "source_repository": args.source_repository,
        "source_revision": args.source_revision,
        "weights_filename": path.name,
        "weights_sha256": digest,
        "classes": ["smoke", "fire"],
        "class_mapping": {"0": "smoke", "1": "fire"},
        "framework": "ultralytics",
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "research_local_only": True,
        "redistribution_verified": False,
        "license_status": args.license_status,
        "source_path_recorded": False,
    }
    output = args.manifest.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
