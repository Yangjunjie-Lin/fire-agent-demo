from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from _bootstrap import ROOT


OUTPUT = ROOT / "outputs/escp_integration/audit/legacy_reference_report.json"
PATTERNS = (
    "espc",
    "outputs/escp_completion",
    "artifacts/espc_",
    "codex/escp-completion",
)
LEGACY_COMPLETION_BRANCH = re.compile(
    r"codex/escp-completion(?!-integration\b)",
    re.IGNORECASE,
)


def _contains_legacy_reference(text: str) -> bool:
    """Return true only for actual legacy references, not the current integration branch."""

    lowered = text.lower()
    if any(pattern in lowered for pattern in PATTERNS[:3]):
        return True
    return LEGACY_COMPLETION_BRANCH.search(text) is not None


def _tracked_matches() -> list[dict[str, object]]:
    result = subprocess.run(
        [
            "git",
            "grep",
            "-n",
            "-i",
            "-e",
            PATTERNS[0],
            "-e",
            PATTERNS[1],
            "-e",
            PATTERNS[2],
            "-e",
            PATTERNS[3],
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    matches = []
    for line in result.stdout.splitlines():
        path, number, text = line.split(":", 2)
        if not _contains_legacy_reference(text):
            continue
        matches.append(
            {
                "path": path.replace("\\", "/"),
                "line": int(number),
                "text": text.strip(),
            }
        )
    return matches


def _category(path: str) -> str:
    if path.startswith("artifacts/escp_integration/historical_"):
        return "historical"
    if path in {
        "configs/architecture/deprecated_imports_v1.yaml",
        "src/fire_agent_demo/agent/espc/__init__.py",
        "tests/architecture/test_canonical_naming.py",
        "tests/architecture/test_deprecated_import_registry.py",
        "tests/stages/decision/escp/test_naming_and_compatibility.py",
        "tests/reproducibility/test_ci_does_not_require_legacy_branch.py",
        "tests/reproducibility/test_runtime_output_roots.py",
        "tests/reproducibility/test_workflow_artifact_paths_exist.py",
    }:
        return "compatibility"
    if path == ".gitignore":
        return "allowed"
    if path == "scripts/evaluation/escp/generate_legacy_reference_report.py":
        return "allowed"
    if path == "configs/escp/integration_lineage_v1.json":
        return "historical"
    if path.startswith("artifacts/escp_integration/audit/"):
        return "historical"
    return "violation"


def main() -> int:
    allowed = []
    violations = []
    counts = {"compatibility": 0, "historical": 0}
    for match in _tracked_matches():
        category = _category(str(match["path"]))
        item = {**match, "category": category}
        if category == "violation":
            violations.append(item)
        else:
            allowed.append(item)
            if category in counts:
                counts[category] += 1
    payload = {
        "schema_version": "escp-legacy-reference-report-v1",
        "active_legacy_reference_count": len(violations),
        "compatibility_reference_count": counts["compatibility"],
        "historical_reference_count": counts["historical"],
        "allowed_references": allowed,
        "violations": violations,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "active_legacy_reference_count": len(violations),
                "compatibility_reference_count": counts["compatibility"],
                "historical_reference_count": counts["historical"],
            },
            indent=2,
        )
    )
    return 1 if violations else 0


raise SystemExit(main())
