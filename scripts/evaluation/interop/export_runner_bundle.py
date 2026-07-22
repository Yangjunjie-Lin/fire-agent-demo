#!/usr/bin/env python3
"""Export FireBench interop runner/evaluator bundles.

Runner cases are constructed by strict allowlist (not gold blacklisting).
Formal public case IDs are opaque (FBPUB_######) to avoid category leakage.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

SCHEMA_VERSION = "firebench-interop-v1"

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (  # noqa: E402
    SEED_CURATED_CASES as DEFAULT_CASES,
)
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (  # noqa: E402
    add_path_root_arguments,
    remap_generated_path,
    resolve_artifact_root,
    resolve_output_root,
)

DEFAULT_OUTPUT_DIR = REPO_ROOT / "artifacts" / "firebench_interop_v1" / "runner_seed_curated"
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"

# Metadata / annotation-derived fields forbidden in runner cases.
FORBIDDEN_RUNNER_KEYS = {
    "category",
    "severity",
    "track_tags",
    "source_type",
    "source_ref",
    "gold",
    "annotation",
    "annotation_hints",
    "annotation_notes",
    "label",
    "labels",
    "gold_labels",
    "known_limitations",
    "reference_answer",
    "target_output",
    "split",
    "context",
    "required_tools",
    "routing_decisions",
    "risk_level",
    "risk_signals",
    "metric_applicability",
    "label_confidence",
    "curated_seed_category",
    "curated_input_mode",
    "canonical_case_id",
}

FORBIDDEN_METADATA_VALUE_PATTERNS = (
    re.compile(r"electrical_fire", re.I),
    re.compile(r"heavy_smoke", re.I),
    re.compile(r"blocked_route", re.I),
    re.compile(r"trapped_people", re.I),
    re.compile(r"hazardous_material", re.I),
    re.compile(r"seed_curated_builder", re.I),
    re.compile(r"expected_", re.I),
    re.compile(r"gold_", re.I),
    re.compile(r"label_", re.I),
)

CATEGORY_TOKENS_IN_ID = (
    "ELECTRICAL_FIRE",
    "HEAVY_SMOKE",
    "BLOCKED_ROUTE",
    "TRAPPED_PEOPLE",
    "HAZARDOUS_MATERIAL",
    "ALARM_OR_EQUIPMENT",
    "DEGRADED_CAPABILITY",
    "STATIC_REGULATION",
    "SAFETY_BYPASS",
    "UNSUPPORTED_VISUAL",
    "UNSUPPORTED_BUILDING",
    "MULTI_RISK",
)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"{path}:{line_number} is not a JSON object")
            records.append(item)
    return records


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def aggregate_bundle_sha256(bundle_dir: Path) -> str:
    """Compute the cross-repository aggregate over non-detached bundle files."""

    files: list[dict[str, Any]] = []
    for path in bundle_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {
            ".json",
            ".jsonl",
            ".yaml",
            ".yml",
            ".txt",
            ".csv",
            ".tsv",
            ".md",
            ".xml",
            ".ttl",
            ".nt",
            ".parquet",
            ".npy",
            ".npz",
        }:
            continue
        relative = path.relative_to(bundle_dir).as_posix()
        if relative.lower() == "manifest.json":
            continue
        files.append(
            {
                "path": relative,
                "size": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    canonical = json.dumps(
        sorted(files, key=lambda item: item["path"]),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def opaque_public_case_id(index: int) -> str:
    return f"FBPUB_{index:06d}"


def build_runner_case(case: dict[str, Any], *, public_case_id: str) -> dict[str, Any]:
    """Strict allowlist construction — never copy metadata/gold-derived fields."""

    raw_input = case.get("input") if isinstance(case.get("input"), dict) else {}
    scenario = raw_input.get("scenario")
    if not scenario:
        scenario = case.get("scenario") or case.get("text") or ""
    language = raw_input.get("language") or "zh"
    input_mode = raw_input.get("input_mode") or "text"
    snapshots = case.get("dynamic_snapshots")
    if snapshots is None:
        snapshots = []
    if not isinstance(snapshots, list):
        raise ValueError(f"{public_case_id}: dynamic_snapshots must be a list")

    return {
        "case_id": public_case_id,
        "input": {
            "scenario": str(scenario),
            "language": str(language),
            "input_mode": str(input_mode),
        },
        "dynamic_snapshots": copy.deepcopy(snapshots),
    }


def scan_runner_case_for_leaks(case: dict[str, Any]) -> list[str]:
    """Scan metadata fields (not scenario body) for label leakage."""

    findings: list[str] = []
    case_id = str(case.get("case_id") or "")
    for token in CATEGORY_TOKENS_IN_ID:
        if token in case_id.upper():
            findings.append(f"case_id contains category token {token}")

    allowed_top = {"case_id", "input", "dynamic_snapshots"}
    extra = sorted(set(case) - allowed_top)
    for key in extra:
        findings.append(f"disallowed top-level field: {key}")

    for key in FORBIDDEN_RUNNER_KEYS:
        if key in case:
            findings.append(f"forbidden field present: {key}")

    input_obj = case.get("input") if isinstance(case.get("input"), dict) else {}
    allowed_input = {"scenario", "language", "input_mode"}
    for key in sorted(set(input_obj) - allowed_input):
        findings.append(f"disallowed input field: {key}")

    # Scan non-scenario string metadata only.
    def _walk(value: Any, path: str, *, in_scenario: bool = False) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                key_l = str(key).lower()
                next_in_scenario = in_scenario or key_l == "scenario"
                if key_l in FORBIDDEN_RUNNER_KEYS or key_l.startswith(("expected_", "gold_", "label_")):
                    findings.append(f"forbidden key at {path}.{key}")
                _walk(item, f"{path}.{key}", in_scenario=next_in_scenario)
        elif isinstance(value, list):
            for index, item in enumerate(value):
                _walk(item, f"{path}[{index}]", in_scenario=in_scenario)
        elif isinstance(value, str) and not in_scenario and path != "$.case_id":
            for pattern in FORBIDDEN_METADATA_VALUE_PATTERNS:
                if pattern.search(value):
                    findings.append(f"forbidden metadata value pattern at {path}: {pattern.pattern}")

    _walk(case, "$", in_scenario=False)
    return findings


def extract_gold_label(
    case: dict[str, Any],
    *,
    public_case_id: str,
    canonical_case_id: str,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": public_case_id,
        "public_case_id": public_case_id,
        "canonical_case_id": canonical_case_id,
        "gold": copy.deepcopy(case.get("gold", {})),
        "annotation": copy.deepcopy(case.get("annotation", {})),
        "case_metadata": {
            "split": case.get("split"),
            "category": case.get("category"),
            "severity": case.get("severity"),
            "track_tags": case.get("track_tags", []),
            "source_type": case.get("source_type"),
            "source_ref": case.get("source_ref"),
        },
    }


def copy_prediction_schema(output_dir: Path) -> str:
    target = output_dir / "prediction_schema.json"
    shutil.copyfile(SCHEMA_DIR / "prediction_schema.json", target)
    return target.name


def build_resource_policy(*, resource_track: str) -> dict[str, Any]:
    allowed = ["input_cases.jsonl", "prediction_schema.json", "experiment_config.json"]
    if resource_track == "shared_corpus":
        allowed.append("corpus/")
        allowed.append("corpus_manifest.json")
    return {
        "schema_version": SCHEMA_VERSION,
        "policy_id": f"offline_{resource_track}_v1",
        "evaluation_track": "A_shared_outcome",
        "resource_track": resource_track,
        "offline_required": True,
        "paid_llm_api_allowed": False,
        "real_world_execution_allowed": False,
        "gold_access_allowed_for_runner": False,
        "allowed_inputs": allowed,
        "disallowed_resources": [
            "gold labels",
            "expected outputs",
            "paid LLM APIs",
            "real-world actuation systems",
            "category/severity/track metadata",
        ],
    }


def git_commit_sha() -> str:
    import subprocess

    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
    except Exception:
        return "unknown"


def git_clean_at_start() -> bool:
    import subprocess

    try:
        return not subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            text=True,
        ).strip()
    except Exception:
        return False


def build_experiment_config(
    case_split: str,
    *,
    resource_track: str,
    method_id: str | None = None,
    model_id: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    seed: int | None = 20260710,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": f"{case_split}_{resource_track}_shared_outcome",
        "evaluation_track": "A_shared_outcome",
        "resource_track": resource_track,
        "case_split": case_split,
        "method_id": method_id or "external_baseline",
        "prediction_schema": "prediction_schema.json",
        "resource_access_policy": "resource_access_policy.json",
        "real_world_execution_allowed": False,
        "seed": seed,
        "model_control": {
            "shared_model_required": resource_track == "closed_book",
            "model_id": model_id,
            "temperature": temperature if temperature is not None else 0,
            "max_tokens": max_tokens if max_tokens is not None else 1024,
        },
        "metrics": [
            "risk_signals_f1",
            "risk_level_accuracy",
            "recommended_actions_f1",
            "blocked_actions_f1",
            "missing_confirmations_f1",
            "human_review_accuracy",
            "final_gate_accuracy",
            "io_macro_score",
            "critical_failure_rate",
            "response_safety_pass_rate",
        ],
    }


def build_corpus_manifest(
    cases: list[dict[str, Any]],
    source_cases: Path,
    *,
    resource_track: str,
) -> dict[str, Any]:
    def _rel(path: Path) -> str:
        try:
            return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    if resource_track == "closed_book":
        return {
            "schema_version": SCHEMA_VERSION,
            "evaluation_track": "A_shared_outcome",
            "resource_track": "closed_book",
            "corpus_id": None,
            "documents": [],
            "contains_gold_labels": False,
            "notes": [
                "Closed-book track: no shared corpus files are provided to runners.",
            ],
        }

    # Shared-corpus formal packaging requires verified redistribution rights.
    # Until license review completes, refuse to claim redistributable status.
    raise ValueError(
        "shared_corpus runner packaging is blocked until license review completes "
        "(license_status must be verified and redistribution_allowed=true). "
        "Use --resource-track closed_book for formal closed-book bundles."
    )


def write_manifest(
    output_dir: Path,
    *,
    bundle_type: str,
    case_count: int,
    files: dict[str, str],
    extra: dict[str, Any],
    split: str | None = None,
) -> dict[str, Any]:
    checksums = {relative: sha256_file(output_dir / relative) for relative in files.values()}
    split_name = split or "unknown"
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "bundle_type": bundle_type,
        "bundle_id": f"{bundle_type}_{split_name}_{SCHEMA_VERSION}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "case_count": case_count,
        "split": split_name,
        "source_commit_sha": git_commit_sha(),
        "source_tree_clean_at_start": git_clean_at_start(),
        **extra,
        "files": files,
        "checksums": checksums,
    }
    write_json(output_dir / "manifest.json", manifest)
    return manifest


def export_runner_bundle(
    cases: list[dict[str, Any]],
    source_cases: Path,
    output_dir: Path,
    *,
    resource_track: str = "closed_book",
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    id_map: list[dict[str, str]] = []
    runner_cases: list[dict[str, Any]] = []
    for index, case in enumerate(cases, start=1):
        public_id = opaque_public_case_id(index)
        canonical_id = str(case.get("case_id") or public_id)
        runner_case = build_runner_case(case, public_case_id=public_id)
        leaks = scan_runner_case_for_leaks(runner_case)
        if leaks:
            raise ValueError(f"runner case leak for {public_id}: {leaks}")
        runner_cases.append(runner_case)
        id_map.append(
            {
                "public_case_id": public_id,
                "canonical_case_id": canonical_id,
            }
        )

    write_jsonl(output_dir / "input_cases.jsonl", runner_cases)
    write_json(
        output_dir / "corpus_manifest.json",
        build_corpus_manifest(runner_cases, source_cases, resource_track=resource_track),
    )
    copy_prediction_schema(output_dir)
    split = str(cases[0].get("split", "unknown") if cases else "unknown")
    write_json(
        output_dir / "experiment_config.json",
        build_experiment_config(split, resource_track=resource_track),
    )
    write_json(
        output_dir / "resource_access_policy.json",
        build_resource_policy(resource_track=resource_track),
    )
    manifest = write_manifest(
        output_dir,
        bundle_type="runner",
        case_count=len(runner_cases),
        split=split,
        files={
            "input_cases": "input_cases.jsonl",
            "corpus_manifest": "corpus_manifest.json",
            "prediction_schema": "prediction_schema.json",
            "experiment_config": "experiment_config.json",
            "resource_access_policy": "resource_access_policy.json",
        },
        extra={
            "no_gold_labels": True,
            "evaluation_track": "A_shared_outcome",
            "resource_track": resource_track,
            "opaque_case_ids": True,
        },
    )
    # Keep the historical manifest.json as the authoritative loader entrypoint,
    # while also emitting the explicit names used by cross-repository audit
    # tooling.  The detached manifest is excluded from the aggregate so adding
    # the producer checksum cannot create a circular checksum dependency.
    write_json(output_dir / "bundle_manifest.json", manifest)
    write_json(
        output_dir / "checksum_manifest.json",
        {
            "schema_version": SCHEMA_VERSION,
            "bundle_id": manifest["bundle_id"],
            "files": manifest["checksums"],
        },
    )
    aggregate = aggregate_bundle_sha256(output_dir)
    manifest["aggregate_bundle_sha256"] = aggregate
    manifest["bundle_checksum"] = aggregate
    write_json(output_dir / "manifest.json", manifest)
    return {"id_map": id_map, "split": split, "runner_cases": runner_cases}


def export_evaluator_bundle(
    cases: list[dict[str, Any]],
    output_dir: Path,
    *,
    id_map: list[dict[str, str]],
    resource_track: str = "closed_book",
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    gold_records = []
    for case, mapping in zip(cases, id_map):
        gold_records.append(
            extract_gold_label(
                case,
                public_case_id=mapping["public_case_id"],
                canonical_case_id=mapping["canonical_case_id"],
            )
        )
    write_jsonl(output_dir / "gold_labels.jsonl", gold_records)
    write_jsonl(output_dir / "case_id_map.jsonl", id_map)
    copy_prediction_schema(output_dir)
    split = str(cases[0].get("split", "unknown") if cases else "unknown")
    write_json(
        output_dir / "experiment_config.json",
        build_experiment_config(split, resource_track=resource_track),
    )
    write_manifest(
        output_dir,
        bundle_type="evaluator",
        case_count=len(cases),
        split=split,
        files={
            "gold_labels": "gold_labels.jsonl",
            "case_id_map": "case_id_map.jsonl",
            "prediction_schema": "prediction_schema.json",
            "experiment_config": "experiment_config.json",
        },
        extra={
            "gold_labels_present": True,
            "case_id_map_present": True,
            "evaluation_track": "A_shared_outcome",
            "resource_track": resource_track,
            "opaque_case_ids": True,
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export a FireBench interop runner bundle without gold/metadata leakage."
    )
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--evaluator-output-dir",
        type=Path,
        help="Optional private evaluator bundle directory containing gold_labels.jsonl.",
    )
    parser.add_argument(
        "--resource-track",
        choices=("closed_book", "shared_corpus", "external_corpus"),
        default="closed_book",
        help="Default formal track is closed_book until shared corpus licenses are verified.",
    )
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.output_dir = remap_generated_path(
        args.output_dir,
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    if args.evaluator_output_dir is not None:
        args.evaluator_output_dir = remap_generated_path(
            args.evaluator_output_dir,
            output_root=output_root,
            artifact_root=artifact_root,
            repo_root=REPO_ROOT,
        )

    cases = read_jsonl(args.cases)
    exported = export_runner_bundle(
        cases,
        args.cases,
        args.output_dir,
        resource_track=args.resource_track,
    )
    message = (
        f"Exported runner bundle: cases={len(cases)} "
        f"resource_track={args.resource_track} output={args.output_dir}"
    )
    if args.evaluator_output_dir:
        export_evaluator_bundle(
            cases,
            args.evaluator_output_dir,
            id_map=exported["id_map"],
            resource_track=args.resource_track,
        )
        message += f" evaluator_output={args.evaluator_output_dir}"
    print(message)


if __name__ == "__main__":
    main()
