#!/usr/bin/env python3
"""Validate FrozenPredictionBundle usage without executing either evaluation plane."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = REPO_ROOT / "src"
for candidate in (REPO_ROOT, SRC_ROOT):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from fire_agent_demo.shared.evaluation_contracts import (  # noqa: E402
    load_bundle,
    sha256_file,
    validate_bundle,
)


USAGES = ("fixture", "development", "formal", "external-live")


def validate_for_usage(*, bundle: str | Path, usage: str) -> dict[str, Any]:
    if usage not in USAGES:
        raise ValueError(f"unsupported bundle usage: {usage}")
    path = Path(bundle)
    start_sha = sha256_file(path)
    payload = validate_bundle(load_bundle(path))
    if sha256_file(path) != start_sha:
        raise RuntimeError("FrozenPredictionBundle changed during validation")

    execution_class = str(payload.get("execution_class") or "")
    placeholders = list(payload.get("placeholder_fields") or [])
    complete = payload.get("reproducibility_complete") is True
    if payload.get("real_world_execution_allowed") is not False:
        raise ValueError("bundle usage requires real_world_execution_allowed=false")
    if payload.get("allow_persist") is not False:
        raise ValueError("bundle usage requires allow_persist=false")

    if usage == "fixture":
        if execution_class != "fixture":
            raise ValueError("fixture usage requires execution_class=fixture")
    elif usage == "development":
        if execution_class != "development":
            raise ValueError("development usage requires execution_class=development")
        if placeholders or not complete:
            raise ValueError("development usage requires complete provenance without placeholders")
    elif usage == "formal":
        if execution_class != "formal":
            raise ValueError("formal usage requires execution_class=formal")
        if placeholders or not complete:
            raise ValueError("formal usage requires complete provenance without placeholders")
    elif execution_class not in {"development", "formal"} or placeholders or not complete:
        raise ValueError(
            "external-live usage accepts only provenance-complete development/formal bundles"
        )

    return {
        "schema_version": "frozen-prediction-bundle-usage-validation-v1",
        "bundle_path": path.as_posix(),
        "bundle_sha256": start_sha,
        "usage": usage,
        "execution_class": execution_class,
        "placeholder_fields": placeholders,
        "reproducibility_complete": complete,
        "resource_bundle_status": payload.get("resource_bundle_status"),
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "valid": True,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True)
    parser.add_argument("--usage", required=True, choices=USAGES)
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    report = validate_for_usage(bundle=args.bundle, usage=args.usage)
    text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
