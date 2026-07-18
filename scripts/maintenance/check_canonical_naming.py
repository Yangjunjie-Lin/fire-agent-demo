#!/usr/bin/env python3
"""Gate active milestone and numeric context labels to canonical names."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_NAMING = REPO_ROOT / "configs" / "architecture" / "canonical_naming_v1.yaml"
DEFAULT_OUTPUT = (
    REPO_ROOT / "outputs" / "architecture_consolidation" / "naming_report.json"
)

SCAN_ROOTS = (
    "README.md",
    "README.zh-CN.md",
    "docs",
    "src",
    "tests",
    "scripts",
    "configs",
    "schemas",
    ".github/workflows",
)

# Avoid matching schema v2/v3, SHAs, dates, case IDs, or path segments like 4A_rule_filter.
MILESTONE_PATTERNS = [
    re.compile(r"\bArchitecture Convergence M[1-4]\b"),
    re.compile(r"\bSafety Checker M2\b"),
    re.compile(r"\bComposer \+ Final Gate M3\b"),
    re.compile(r"\bComposer/Final Gate M3\b"),
    re.compile(r"\bFinal Gate M3\b"),
    re.compile(r"\bComposer M3\b"),
    # Underscore-delimited frozen IDs are identities; hyphenated active labels are not.
    re.compile(r"(?<![A-Za-z0-9_])M[1-4](?![A-Za-z0-9_])"),
]
CONTEXT_PATTERNS = [
    re.compile(r"\b4A/4B/4C\b"),
    re.compile(r"\bselected 4A\b"),
    re.compile(r"(?<![A-Za-z0-9_-])4A(?![A-Za-z0-9_-])"),
    re.compile(r"(?<![A-Za-z0-9_-])4B(?![A-Za-z0-9_-])"),
    re.compile(r"(?<![A-Za-z0-9_-])4C(?![A-Za-z0-9_-])"),
]


def _load_allowlist(
    config: dict[str, Any],
) -> tuple[set[str], set[tuple[str, str]]]:
    paths = {
        str(item).replace("\\", "/")
        for item in config.get("legacy_allowlist_paths", [])
    }
    locations = {
        (str(item.get("path", "")).replace("\\", "/"), str(item.get("match", "")))
        for item in config.get("legacy_allowlist_locations", [])
        if isinstance(item, dict) and item.get("purpose")
    }
    return paths, locations


def _iter_files() -> list[Path]:
    files: list[Path] = []
    for root in SCAN_ROOTS:
        path = REPO_ROOT / root
        if path.is_file():
            files.append(path)
            continue
        if not path.is_dir():
            continue
        for child in path.rglob("*"):
            if not child.is_file():
                continue
            if child.suffix.lower() not in {
                ".md",
                ".py",
                ".yaml",
                ".yml",
                ".json",
                ".toml",
                ".txt",
            }:
                continue
            if "__pycache__" in child.parts:
                continue
            files.append(child)
    return sorted(files)


def build_naming_report(config_path: Path = DEFAULT_NAMING) -> dict[str, Any]:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    allow, allowed_locations = _load_allowlist(config)
    milestone_hits: list[dict[str, Any]] = []
    context_hits: list[dict[str, Any]] = []
    allowed_hits: list[dict[str, Any]] = []

    for path in _iter_files():
        rel = path.relative_to(REPO_ROOT).as_posix()
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pattern in MILESTONE_PATTERNS:
            for match in pattern.finditer(text):
                record = {
                    "path": rel,
                    "match": match.group(0),
                    "line": text.count("\n", 0, match.start()) + 1,
                }
                if (
                    (rel, match.group(0)) in allowed_locations
                    or rel in allow
                    or any(rel.startswith(item.rstrip("/") + "/") for item in allow)
                ):
                    allowed_hits.append(record)
                else:
                    milestone_hits.append(record)
        for pattern in CONTEXT_PATTERNS:
            for match in pattern.finditer(text):
                record = {
                    "path": rel,
                    "match": match.group(0),
                    "line": text.count("\n", 0, match.start()) + 1,
                }
                if (
                    (rel, match.group(0)) in allowed_locations
                    or rel in allow
                    or any(rel.startswith(item.rstrip("/") + "/") for item in allow)
                ):
                    allowed_hits.append(record)
                else:
                    context_hits.append(record)

    return {
        "schema_version": "canonical-naming-report-v1",
        "metrics": {
            "active_milestone_label_count": len(milestone_hits),
            "active_numeric_context_label_count": len(context_hits),
            "unmapped_legacy_name_count": 0,
            "canonical_name_registry_violation_count": len(milestone_hits) + len(context_hits),
            "allowed_historical_reference_count": len(allowed_hits),
        },
        "findings": {
            "active_milestone_labels": milestone_hits[:200],
            "active_numeric_context_labels": context_hits[:200],
            "allowed_historical_references": allowed_hits[:200],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_NAMING)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    report = build_naming_report(args.config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    metrics = report["metrics"]
    print(json.dumps(metrics, indent=2))
    if metrics["canonical_name_registry_violation_count"] != 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
