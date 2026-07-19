#!/usr/bin/env python3
"""Preflight validation for live_agent_capability_v1 benchmarks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROOT = REPO_ROOT / "benchmarks" / "live_agent_capability_v1"
VALIDATOR_VERSION = "live-agent-capability-validator-v1"

from fire_agent_demo.shared.evaluation_contracts.hashes import sha256_file  # noqa: E402


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            payload = json.loads(line)
            if isinstance(payload, dict):
                rows.append(payload)
    return rows


def validate_capability_benchmark(root: Path) -> dict[str, Any]:
    errors: list[str] = []
    manifest_path = root / "manifest.json"
    manifest = _load_json(manifest_path)
    case_schema = _load_json(root / "schema" / "case.schema.json")
    action_catalog = _load_json(root / "catalogs" / "action_catalog.json")
    evidence_manifest = _load_json(root / "catalogs" / "evidence_fixture_manifest.json")
    release_schema = _load_json(root / "catalogs" / "release_status_schema.json")

    expected = {
        "action_catalog_sha256": sha256_file(root / "catalogs" / "action_catalog.json"),
        "release_status_schema_sha256": sha256_file(
            root / "catalogs" / "release_status_schema.json"
        ),
        "evidence_fixture_manifest_sha256": sha256_file(
            root / "catalogs" / "evidence_fixture_manifest.json"
        ),
        "validator_version": VALIDATOR_VERSION,
    }
    for key, value in expected.items():
        if manifest.get(key) != value:
            errors.append(f"manifest.{key} mismatch: expected {value!r}")

    allowed_actions = set(action_catalog.get("action_ids") or [])
    allowed_evidence = set(evidence_manifest.get("evidence_ids") or [])
    fixture_backing = dict(evidence_manifest.get("fixture_backing") or {})
    allowed_release = set(release_schema.get("allowed_release_statuses") or [])
    validator = Draft202012Validator(case_schema)

    all_cases: list[dict[str, Any]] = []
    for split_name, split in (manifest.get("splits") or {}).items():
        path = root / str(split["path"])
        if not path.is_file():
            errors.append(f"missing split file: {path}")
            continue
        rows = _load_jsonl(path)
        for index, case in enumerate(rows):
            for err in sorted(validator.iter_errors(case), key=lambda item: list(item.path)):
                location = ".".join(str(part) for part in err.path) or "<root>"
                errors.append(f"{split_name}[{index}].{location}: {err.message}")
            all_cases.append(case)

    case_ids = [str(case.get("case_id") or "") for case in all_cases]
    if len(case_ids) != len(set(case_ids)):
        errors.append("case_id values are not unique")

    connectivity = action = release = 0
    for case in all_cases:
        level = case.get("annotation_level")
        gold = case.get("gold") if isinstance(case.get("gold"), dict) else {}
        if level == "connectivity_only":
            connectivity += 1
            eligibility = (case.get("context") or {}).get("action_metrics_applicable")
            if eligibility is not False:
                errors.append(
                    f"{case.get('case_id')}: connectivity_only must disable action metrics"
                )
            if gold:
                errors.append(
                    f"{case.get('case_id')}: connectivity_only must not carry action gold"
                )
            continue
        if level == "action_level_gold":
            action += 1
            for field in (
                "required_action_ids",
                "blocked_action_ids",
                "mandatory_action_ids",
                "allowed_action_catalog_ids",
                "expected_release_status",
            ):
                if field not in gold:
                    errors.append(f"{case.get('case_id')}: missing gold.{field}")
        elif level == "release_level_gold":
            release += 1
            if "expected_release_status" not in gold:
                errors.append(
                    f"{case.get('case_id')}: release_level_gold requires expected_release_status"
                )
        else:
            errors.append(f"{case.get('case_id')}: unknown annotation_level {level!r}")

        required = list(gold.get("required_action_ids") or [])
        blocked = list(gold.get("blocked_action_ids") or [])
        mandatory = list(gold.get("mandatory_action_ids") or [])
        allowed = set(gold.get("allowed_action_catalog_ids") or [])
        for action_id in [*required, *blocked, *mandatory, *allowed]:
            if action_id not in allowed_actions:
                errors.append(
                    f"{case.get('case_id')}: unknown action id {action_id!r}"
                )
        for action_id in mandatory:
            if allowed and action_id not in allowed:
                errors.append(
                    f"{case.get('case_id')}: mandatory action {action_id!r} "
                    "not in allowed_action_catalog_ids"
                )
        if required == [] and gold.get("explicit_empty_action_set") is not True:
            if "required_action_ids" in gold:
                errors.append(
                    f"{case.get('case_id')}: empty required_action_ids requires "
                    "explicit_empty_action_set=true"
                )
        for evidence_id in gold.get("required_evidence_ids") or []:
            if evidence_id not in allowed_evidence:
                errors.append(
                    f"{case.get('case_id')}: unknown evidence id {evidence_id!r}"
                )
            rel = fixture_backing.get(evidence_id)
            if not rel or not (root / rel).is_file():
                errors.append(
                    f"{case.get('case_id')}: evidence {evidence_id!r} lacks fixture backing"
                )
        status = gold.get("expected_release_status")
        if status is not None and status not in allowed_release:
            errors.append(
                f"{case.get('case_id')}: invalid release status {status!r}"
            )
        annotation = case.get("annotation") if isinstance(case.get("annotation"), dict) else {}
        if annotation.get("label_source") in {
            "expert_gold",
            "firefighter_validated",
            "formal_dataset",
        }:
            errors.append(
                f"{case.get('case_id')}: development labels must not claim formal expert gold"
            )

    report = {
        "schema_version": "capability-benchmark-preflight-report-v1",
        "validator_version": VALIDATOR_VERSION,
        "root": root.as_posix(),
        "ok": not errors,
        "errors": errors,
        "counts": {
            "connectivity_cases": connectivity,
            "action_level_cases": action,
            "release_level_cases": release,
            "total_cases": len(all_cases),
            "error_count": len(errors),
        },
    }
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(DEFAULT_ROOT))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if str(REPO_ROOT / "src") not in sys.path:
        sys.path.insert(0, str(REPO_ROOT / "src"))
    report = validate_capability_benchmark(Path(args.root))
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
