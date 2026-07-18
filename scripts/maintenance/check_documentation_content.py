#!/usr/bin/env python3
"""Verify restored technical documents cover required topics."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = (
    REPO_ROOT / "configs" / "architecture" / "document_content_requirements_v1.yaml"
)
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "documentation_content_report.json"
)


def build_report(config_path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    required_topic_count = 0
    covered_topic_count = 0
    missing: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    per_document: list[dict[str, Any]] = []

    for rel, spec in (config.get("documents") or {}).items():
        path = REPO_ROOT / rel
        topics = [str(item) for item in spec.get("required_topics") or []]
        required_topic_count += len(topics)
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        lowered = text.lower()
        covered: list[str] = []
        absent: list[str] = []
        seen: set[str] = set()
        for topic in topics:
            key = topic.lower()
            if key in seen:
                duplicates.append({"path": rel, "topic": topic})
                continue
            seen.add(key)
            # Allow multi-token topics to match if all tokens appear.
            tokens = [token for token in re_split(topic) if token]
            ok = all(token.lower() in lowered for token in tokens) if tokens else False
            if ok:
                covered.append(topic)
                covered_topic_count += 1
            else:
                absent.append(topic)
                missing.append({"path": rel, "topic": topic})
        per_document.append(
            {
                "path": rel,
                "exists": path.is_file(),
                "covered_topics": covered,
                "missing_topics": absent,
            }
        )

    rate = (
        covered_topic_count / required_topic_count if required_topic_count else 1.0
    )
    return {
        "schema_version": "documentation-content-report-v1",
        "metrics": {
            "required_topic_count": required_topic_count,
            "covered_topic_count": covered_topic_count,
            "missing_topic_count": len(missing),
            "duplicate_topic_count": len(duplicates),
            "content_preservation_rate": rate,
        },
        "findings": {
            "missing_topics": missing,
            "duplicate_topics": duplicates,
            "documents": per_document,
        },
    }


def re_split(topic: str) -> list[str]:
    return [part for part in topic.replace("/", " ").replace("-", " ").split() if part]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_report(args.config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report["metrics"], indent=2))
    if report["metrics"]["missing_topic_count"] != 0:
        return 1
    if report["metrics"]["content_preservation_rate"] != 1:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
