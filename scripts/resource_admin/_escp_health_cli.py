from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fire_agent_demo.control_planes.resource_admin.resource_health import (
    build_resource_health_report,
)
from fire_agent_demo.shared.resources.loader import load_resource_bundle


def main(default_scope: str = "all") -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--resource-config",
        default="configs/resources/default_v1.yaml",
    )
    parser.add_argument("--expected-fingerprint")
    parser.add_argument("--scope", choices=("all", "4a", "4b", "4c"), default=default_scope)
    parser.add_argument("--output")
    args = parser.parse_args()

    bundle = load_resource_bundle(args.resource_config, repo_root=ROOT, validate=False)
    report = build_resource_health_report(
        bundle, expected_bundle_fingerprint=args.expected_fingerprint
    )
    if args.scope != "all":
        report = {
            **report,
            "scope": args.scope,
            "counts": {
                key: value
                for key, value in report["counts"].items()
                if (
                    args.scope == "4a" and "rule" in key
                    or args.scope == "4b" and any(token in key for token in ("evidence", "triple"))
                    or args.scope == "4c" and key.startswith("dynamic")
                )
            },
        }
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output:
        path = Path(args.output)
        if not path.is_absolute():
            path = ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)
    formal = not bundle.config.safety.allow_unreviewed_assets
    return 0 if report.get("healthy_for_development") and (not formal or report.get("paper_eligible")) else 2
