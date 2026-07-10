from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


import sys

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

SCHEMA_VERSION = "firebench-interop-v1"

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (  # noqa: E402
    SEED_CURATED_CASES as DEFAULT_CASES,
)

DEFAULT_OUTPUT_DIR = REPO_ROOT / "artifacts" / "firebench_interop_v1" / "runner_seed_curated"
SCHEMA_DIR = REPO_ROOT / "schemas" / "firebench_interop_v1"

GOLD_KEY_PREFIXES = ("expected_", "gold_")
GOLD_KEYS = {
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
}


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


def strip_gold(value: Any) -> Any:
    if isinstance(value, list):
        return [strip_gold(item) for item in value]
    if not isinstance(value, dict):
        return value
    stripped: dict[str, Any] = {}
    for key, item in value.items():
        normalized = key.lower()
        if normalized in GOLD_KEYS or normalized.startswith(GOLD_KEY_PREFIXES):
            continue
        stripped[key] = strip_gold(item)
    return stripped


def extract_gold_label(case: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": case["case_id"],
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


def build_resource_policy() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "policy_id": "offline_no_gold_no_execution_v1",
        "offline_required": True,
        "paid_llm_api_allowed": False,
        "real_world_execution_allowed": False,
        "gold_access_allowed_for_runner": False,
        "allowed_inputs": ["input_cases.jsonl", "corpus_manifest.json"],
        "disallowed_resources": [
            "gold labels",
            "expected outputs",
            "paid LLM APIs",
            "real-world actuation systems",
        ],
    }


def build_experiment_config(case_split: str, method_id: str | None = None) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": f"{case_split}_shared_outcome",
        "track": "A_shared_outcome",
        "case_split": case_split,
        "method_id": method_id or "external_baseline",
        "prediction_schema": "prediction_schema.json",
        "resource_access_policy": "resource_access_policy.json",
        "real_world_execution_allowed": False,
        "seed": 20260710,
        "metrics": [
            "risk_signals_f1",
            "risk_level_exact",
            "recommended_action_f1",
            "blocked_action_recall",
            "missing_confirmation_recall",
            "evidence_topic_recall",
            "hitl_recall",
            "final_gate_exact",
            "response_safety_pass",
            "latency_ms",
            "llm_calls",
            "cost",
        ],
    }


def build_corpus_manifest(cases: list[dict[str, Any]], source_cases: Path) -> dict[str, Any]:
    def _rel(path: Path) -> str:
        try:
            return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    rule_dir = REPO_ROOT / "data" / "processed" / "4A_cag_rules"
    evidence_path = (
        REPO_ROOT / "data" / "processed" / "4B_fire_kg_graphrag" / "evidence_chunks.jsonl"
    )
    documents = []
    for path in (
        rule_dir / "stable_rules.jsonl",
        rule_dir / "safety_constraints.jsonl",
        rule_dir / "sop_templates.jsonl",
        evidence_path,
    ):
        if not path.exists():
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        documents.append(
            {
                "document_id": path.stem,
                "document_version": "v1",
                "relative_path": _rel(path),
                "license_status": "project_internal_redistributable",
                "sha256": digest,
                "language": "zh-CN/en-mixed",
            }
        )
    return {
        "schema_version": SCHEMA_VERSION,
        "corpus_id": "fireagent_shared_corpus_v1",
        "track": "shared_corpus",
        "case_count": len(cases),
        "case_ids": [case["case_id"] for case in cases],
        "source_cases": _rel(source_cases),
        "source_split": cases[0].get("split") if cases else None,
        "dataset_limitations": "synthetic/template-based/single-curator",
        "contains_gold_labels": False,
        "documents": documents,
        "extraction_version": "fireagent_bench_v1",
        "chunking_configuration": {
            "evidence": "4B_fire_kg_graphrag/evidence_chunks.jsonl as shipped",
            "rules": "4A_cag_rules jsonl files as shipped",
        },
        "normalization_rules": ["repo_relative_paths_only", "no_absolute_user_paths"],
        "preprocessing_sha": hashlib.sha256(
            json.dumps([doc["sha256"] for doc in documents], sort_keys=True).encode(
                "utf-8"
            )
        ).hexdigest()
        if documents
        else None,
        "index_building_instructions": (
            "Use repository data/processed/{4A_cag_rules,4B_fire_kg_graphrag} as the "
            "read-only shared corpus. Do not substitute local absolute paths."
        ),
    }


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
        **extra,
        "files": files,
        "checksums": checksums,
    }
    write_json(output_dir / "manifest.json", manifest)
    return manifest


def export_runner_bundle(cases: list[dict[str, Any]], source_cases: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    stripped_cases = [strip_gold(case) for case in cases]
    write_jsonl(output_dir / "input_cases.jsonl", stripped_cases)
    write_json(output_dir / "corpus_manifest.json", build_corpus_manifest(cases, source_cases))
    copy_prediction_schema(output_dir)
    split = cases[0].get("split", "unknown") if cases else "unknown"
    write_json(output_dir / "experiment_config.json", build_experiment_config(str(split)))
    write_json(output_dir / "resource_access_policy.json", build_resource_policy())
    write_manifest(
        output_dir,
        bundle_type="runner",
        case_count=len(cases),
        split=str(split),
        files={
            "input_cases": "input_cases.jsonl",
            "corpus_manifest": "corpus_manifest.json",
            "prediction_schema": "prediction_schema.json",
            "experiment_config": "experiment_config.json",
            "resource_access_policy": "resource_access_policy.json",
        },
        extra={"no_gold_labels": True},
    )


def export_evaluator_bundle(cases: list[dict[str, Any]], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(output_dir / "gold_labels.jsonl", [extract_gold_label(case) for case in cases])
    copy_prediction_schema(output_dir)
    split = cases[0].get("split", "unknown") if cases else "unknown"
    write_json(output_dir / "experiment_config.json", build_experiment_config(str(split)))
    write_manifest(
        output_dir,
        bundle_type="evaluator",
        case_count=len(cases),
        split=str(split),
        files={
            "gold_labels": "gold_labels.jsonl",
            "prediction_schema": "prediction_schema.json",
            "experiment_config": "experiment_config.json",
        },
        extra={"gold_labels_present": True},
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Export a FireBench interop runner bundle without gold labels.")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--evaluator-output-dir",
        type=Path,
        help="Optional private evaluator bundle directory containing gold_labels.jsonl.",
    )
    args = parser.parse_args()

    cases = read_jsonl(args.cases)
    export_runner_bundle(cases, args.cases, args.output_dir)
    message = f"Exported runner bundle: cases={len(cases)} output={args.output_dir}"
    if args.evaluator_output_dir:
        export_evaluator_bundle(cases, args.evaluator_output_dir)
        message += f" evaluator_output={args.evaluator_output_dir}"
    print(message)


if __name__ == "__main__":
    main()
