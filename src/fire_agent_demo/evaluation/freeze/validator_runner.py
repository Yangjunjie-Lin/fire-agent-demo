"""Run every freeze validator and collect JSON evidence flags."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import REPO_ROOT
from fire_agent_demo.evaluation.freeze.checksum_validator import validate_checksums
from fire_agent_demo.evaluation.freeze.commit_validator import validate_head_consistency
from fire_agent_demo.evaluation.freeze.leakage_validator import validate_runner_leakage
from fire_agent_demo.evaluation.freeze.mock_formal_validator import (
    validate_mock_formal_isolation,
)
from fire_agent_demo.evaluation.freeze.report_sync_validator import (
    validate_report_sync_paths,
)
from fire_agent_demo.evaluation.freeze.staging import write_json


def flag_from_validator(path: Path, key: str) -> Any:
    """Read a freeze flag from a validator JSON file (never invent True)."""
    if not path.is_file():
        return False
    payload = json.loads(path.read_text(encoding="utf-8"))
    if key not in payload:
        return False
    return payload[key]


def run_validators(
    *,
    validator_dir: Path,
    head_at_start: str,
    interop_runner: Path,
    interop_eval: Path,
    interop_root: Path,
    registry_path: Path,
    summary_path: Path,
    paper_path: Path,
    deterministic_report: dict[str, Any] | None,
    repo_root: Path = REPO_ROOT,
) -> tuple[dict[str, Any], list[str]]:
    """Run real freeze validators and persist JSON; flags are read back from files."""
    validator_dir.mkdir(parents=True, exist_ok=True)
    head_errors: list[str] = []

    registry: dict[str, Any] = {}
    if registry_path.is_file():
        registry = json.loads(registry_path.read_text(encoding="utf-8"))

    runner_manifest_path = interop_runner / "manifest.json"
    evaluator_manifest_path = interop_eval / "manifest.json"
    observed = {
        "result_registry": registry.get("commit_sha"),
        "runner_manifest": (
            json.loads(runner_manifest_path.read_text(encoding="utf-8")).get("source_commit_sha")
            if runner_manifest_path.is_file()
            else None
        ),
        "evaluator_manifest": (
            json.loads(evaluator_manifest_path.read_text(encoding="utf-8")).get("source_commit_sha")
            if evaluator_manifest_path.is_file()
            else None
        ),
    }
    commit_result = validate_head_consistency(expected=head_at_start, observed=observed)
    commit_path = validator_dir / "commit_validator.json"
    write_json(commit_path, commit_result)
    head_errors = list(flag_from_validator(commit_path, "errors") or [])

    leakage = validate_runner_leakage(interop_runner)
    leakage_path = validator_dir / "leakage_validator.json"
    write_json(leakage_path, leakage)

    mock_formal = validate_mock_formal_isolation(interop_root=interop_root)
    mock_path = validator_dir / "mock_formal_validator.json"
    write_json(mock_path, mock_formal)

    report_sync = validate_report_sync_paths(
        registry_path=registry_path,
        summary_path=summary_path,
        paper_path=paper_path,
    )
    sync_path = validator_dir / "report_sync_validator.json"
    write_json(sync_path, report_sync)

    checksum = validate_checksums(
        bundle_dirs=[interop_runner, interop_eval],
        registry=registry if registry else None,
        root=repo_root,
    )
    checksum_path = validator_dir / "checksum_validator.json"
    write_json(checksum_path, checksum)

    if deterministic_report is not None:
        det_path = validator_dir / "deterministic_validator.json"
        write_json(det_path, deterministic_report)

    # Manifest flags MUST come from validator JSON outputs — never hardcoded True.
    flags: dict[str, Any] = {
        "head_consistency_passed": flag_from_validator(commit_path, "head_consistency_passed"),
        "interop_runner_leakage_scan_passed": flag_from_validator(
            leakage_path, "interop_runner_leakage_scan_passed"
        ),
        "mock_formal_isolation_passed": flag_from_validator(
            mock_path, "mock_formal_isolation_passed"
        ),
        "all_reports_synced": flag_from_validator(sync_path, "all_reports_synced"),
        "all_checksums_valid": flag_from_validator(checksum_path, "all_checksums_valid"),
        "deterministic_regeneration_passed": (
            None
            if deterministic_report is None
            else flag_from_validator(
                validator_dir / "deterministic_validator.json",
                "deterministic_regeneration_passed",
            )
        ),
    }
    return flags, head_errors
