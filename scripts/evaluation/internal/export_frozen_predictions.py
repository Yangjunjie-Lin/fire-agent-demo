#!/usr/bin/env python3
"""Build a FrozenPredictionBundle from Internal prediction artifacts."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = REPO_ROOT / "src"
for candidate in (REPO_ROOT, SRC_ROOT):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from fire_agent_demo.shared.evaluation_contracts import (
    PRODUCER_SUITE_INTERNAL,
    SCHEMA_VERSION,
    FrozenPredictionBundle,
    FrozenPredictionRecord,
    sha256_file,
    sha256_json,
    write_bundle,
)
from fire_agent_demo.shared.evaluation_contracts.frozen_prediction_bundle import FrozenCaseRecord
from scripts.evaluation.internal._isolation import refuse_forbidden_imports
from scripts.evaluation.internal._subprocess import write_json
from scripts.evaluation.internal.run_provenance import validate_run_provenance_manifest

DEFAULT_OUTPUT = REPO_ROOT / "outputs" / "evaluation" / "internal" / "predictions"
ASSET_FIELDS = (
    ("capability_manifest", "capability_manifest_sha256"),
    ("runtime_config", "runtime_config_sha256"),
    ("provider_catalog", "provider_catalog_sha256"),
    ("prompt_source", "prompt_sha256"),
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=False, capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        value
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
        for value in [json.loads(line)]
        if isinstance(value, dict)
    ]


def _case_from_source(case: Mapping[str, Any]) -> FrozenCaseRecord:
    return FrozenCaseRecord(
        case_id=str(case.get("case_id") or ""),
        scenario_input=case.get("input") or case.get("scenario_input"),
        annotation_level=None if case.get("annotation_level") is None else str(case["annotation_level"]),
        metric_eligibility=dict(case["metric_eligibility"]) if isinstance(case.get("metric_eligibility"), Mapping) else None,
        gold=dict(case["gold"]) if isinstance(case.get("gold"), Mapping) else None,
        expected_output=case.get("expected_output"),
        retrieval_context=case.get("retrieval_context") or case.get("context"),
        resource_references=case.get("resource_references"),
        metadata=dict(case.get("metadata") or {}) if isinstance(case.get("metadata"), Mapping) else {},
        extras={
            key: value
            for key, value in case.items()
            if key not in {
                "case_id", "input", "scenario_input", "annotation_level",
                "metric_eligibility", "gold", "expected_output",
                "retrieval_context", "context", "resource_references", "metadata",
            }
        },
    )


def _require_asset(
    path: Path | None,
    *,
    field: str,
    execution_class: str,
    placeholders: list[str],
) -> str:
    if path is not None and path.is_file():
        return sha256_file(path)
    if execution_class == "fixture":
        placeholders.append(field)
        return "0" * 64
    raise ValueError(f"missing required {execution_class} provenance asset: {field.removesuffix('_sha256')}")


def evaluate_reproducibility_completeness(
    payload: Mapping[str, Any],
    *,
    verified_fields: set[str] | None = None,
    missing_fields: list[str] | None = None,
    invalid_fields: list[str] | None = None,
) -> dict[str, Any]:
    required = {
        "producer_head_sha", "producer_base_sha", "dataset_sha256",
        "cases_sha256", "predictions_sha256", "runtime_config_sha256",
        "provider_catalog_sha256", "capability_manifest_sha256", "prompt_sha256",
    }
    verified = set(verified_fields or ())
    missing = list(missing_fields or ())
    invalid = list(invalid_fields or ())
    for field in required:
        value = str(payload.get(field) or "")
        if len(value) not in (40, 64) or any(
            ch not in "0123456789abcdef" for ch in value.lower()
        ):
            invalid.append(field)
        elif value == "0" * len(value):
            missing.append(field)
        else:
            verified.add(field)
    if not payload.get("frozen_cases"):
        missing.append("frozen_cases_complete")
    if not payload.get("predictions"):
        missing.append("predictions_complete")
    if set(payload.get("case_ids") or ()) != {
        str(item.get("case_id"))
        for item in payload.get("predictions") or ()
        if isinstance(item, Mapping)
    }:
        invalid.append("case_prediction_sets_equal")
    if payload.get("placeholder_fields"):
        missing.append("placeholder_fields_empty")
    if payload.get("execution_class") == "fixture":
        missing.append("fixture_only")
    if payload.get("working_tree_clean") is False:
        invalid.append("working_tree_policy_valid")
    if int(payload.get("repetitions") or 0) < (3 if payload.get("execution_class") == "formal" else 1):
        invalid.append("repetition_policy_valid")
    complete = not missing and not invalid
    return {
        "complete": complete,
        "verified_fields": sorted(verified),
        "missing_fields": sorted(set(missing)),
        "placeholder_fields": sorted(str(item) for item in payload.get("placeholder_fields") or ()),
        "invalid_fields": sorted(set(invalid)),
    }


def build_bundle_from_predictions(
    *,
    predictions_path: Path,
    cases_path: Path | None = None,
    capability_manifest: Path | None = None,
    runtime_config: Path | None = None,
    provider_catalog: Path | None = None,
    prompt_source: Path | None = None,
    resource_bundle_manifest: Path | None = None,
    resource_bundle_status: str | None = None,
    working_tree_clean_manifest: Path | None = None,
    bundle_id: str | None = None,
    agent_provider_id: str | None = None,
    execution_class: str = "development",
    producer_head_sha: str | None = None,
    producer_base_sha: str | None = None,
    working_tree_clean_override: bool | None = None,
) -> FrozenPredictionBundle:
    if execution_class not in {"fixture", "development", "formal"}:
        raise ValueError("unsupported execution_class")
    rows = _read_jsonl(predictions_path)
    if not rows:
        raise ValueError("predictions file is empty")
    if execution_class != "fixture" and not predictions_path.is_file():
        raise ValueError("missing required development provenance asset: predictions")
    if cases_path is None and execution_class != "fixture":
        raise ValueError("missing required development provenance asset: cases")
    case_source = {
        str(case.get("case_id") or ""): case
        for case in (_read_jsonl(cases_path) if cases_path and cases_path.is_file() else [])
    }
    placeholders: list[str] = []
    records: list[FrozenPredictionRecord] = []
    frozen_cases: list[FrozenCaseRecord] = []
    case_ids: list[str] = []
    models: list[str] = []
    variants: list[str] = []
    max_repetition = 1
    for row in rows:
        case_id = str(row.get("case_id") or "")
        model = str(row.get("model") or row.get("agent_model") or "")
        variant = str(row.get("variant") or row.get("agent_variant") or "")
        repetition = int(row.get("repetition") or 1)
        if not case_id or not model or not variant:
            raise ValueError("prediction rows require case_id, model, and variant")
        source = case_source.get(case_id)
        if source is None and isinstance(row.get("input_case"), Mapping):
            source = dict(row["input_case"])
        if source is None:
            raise ValueError(f"missing canonical case content for case_id={case_id!r}")
        if case_id not in case_ids:
            case_ids.append(case_id)
            frozen_cases.append(_case_from_source(source))
        if model not in models:
            models.append(model)
        if variant not in variants:
            variants.append(variant)
        max_repetition = max(max_repetition, repetition)
        actual = row.get("actual_output", row.get("output_text"))
        records.append(FrozenPredictionRecord(
            case_id=case_id, model=model, variant=variant, repetition=repetition,
            actual_output=None if actual is None else str(actual),
            external_prediction=dict(row["external_prediction"]) if isinstance(row.get("external_prediction"), Mapping) else None,
            metadata={
                key: value for key, value in row.items()
                if key not in {"case_id", "model", "variant", "repetition", "actual_output", "output_text", "external_prediction", "real_world_execution_allowed", "allow_persist"}
            },
        ))
    frozen_payload = [item.to_dict() for item in frozen_cases]
    predictions_payload = [item.to_dict() for item in records]
    head = producer_head_sha or _git("rev-parse", "HEAD")
    base = producer_base_sha or _git("merge-base", "HEAD", "origin/develop") or _git("rev-parse", "HEAD~1")
    if len(head) != 40 or len(base) != 40:
        raise ValueError("producer Git provenance is unavailable")
    dataset_sha = sha256_file(cases_path) if cases_path and cases_path.is_file() else "0" * 64
    asset_paths = {
        "capability_manifest": capability_manifest,
        "runtime_config": runtime_config,
        "provider_catalog": provider_catalog,
        "prompt_source": prompt_source,
    }
    asset_hashes = {
        hash_field: _require_asset(asset_paths[name], field=hash_field, execution_class=execution_class, placeholders=placeholders)
        for name, hash_field in ASSET_FIELDS
    }
    if execution_class == "fixture" and cases_path is None:
        placeholders.append("dataset_sha256")
    if resource_bundle_status is None:
        if execution_class == "fixture":
            resource_bundle_status = "placeholder"
        else:
            raise ValueError("resource_bundle_status must be explicitly declared")
    if resource_bundle_status == "present":
        resource_sha = _require_asset(resource_bundle_manifest, field="resource_bundle_sha256", execution_class=execution_class, placeholders=placeholders)
    elif resource_bundle_status == "not_applicable":
        resource_sha = "0" * 64
        if execution_class != "fixture" and resource_bundle_manifest is not None:
            resource_sha = sha256_file(resource_bundle_manifest)
    elif resource_bundle_status == "placeholder":
        resource_sha = "0" * 64
        placeholders.append("resource_bundle_sha256")
    else:
        raise ValueError("invalid resource_bundle_status")
    working_tree_clean = (
        bool(working_tree_clean_override)
        if working_tree_clean_override is not None
        else _git("status", "--porcelain") == ""
    )
    if working_tree_clean_manifest and working_tree_clean_manifest.is_file():
        value = json.loads(working_tree_clean_manifest.read_text(encoding="utf-8"))
        working_tree_clean = bool(value.get("working_tree_clean", value) if isinstance(value, (dict, bool)) else False)
    if execution_class == "formal" and not working_tree_clean:
        raise ValueError("formal bundle requires working_tree_clean=true")
    bundle = FrozenPredictionBundle(
        schema_version=SCHEMA_VERSION,
        bundle_id=bundle_id or f"internal_frozen_{_utc_now().replace(':', '').replace('-', '')}",
        producer_suite=PRODUCER_SUITE_INTERNAL,
        producer_head_sha=head,
        producer_base_sha=base,
        dataset_sha256=dataset_sha,
        resource_bundle_sha256=resource_sha,
        runtime_config_sha256=asset_hashes["runtime_config_sha256"],
        provider_catalog_sha256=asset_hashes["provider_catalog_sha256"],
        capability_manifest_sha256=asset_hashes["capability_manifest_sha256"],
        prompt_sha256=asset_hashes["prompt_sha256"],
        cases_sha256=sha256_json(frozen_payload),
        predictions_sha256=sha256_json(predictions_payload),
        case_ids=tuple(case_ids),
        models=tuple(models),
        variants=tuple(variants),
        repetitions=max_repetition,
        created_at=_utc_now(),
        real_world_execution_allowed=False,
        allow_persist=False,
        predictions=tuple(records),
        execution_class=execution_class,
        placeholder_fields=tuple(sorted(set(placeholders))),
        reproducibility_complete=False,
        frozen_cases=tuple(frozen_cases),
        resource_bundle_status=resource_bundle_status,
        agent_provider_id=agent_provider_id or str(rows[0].get("agent_provider_id") or "") or None,
        agent_model=models[0] if models else None,
        agent_variant=variants[0] if variants else None,
        working_tree_clean=working_tree_clean,
        provenance_validation=None,
    )
    verified_fields = {hash_field for name, hash_field in ASSET_FIELDS if asset_paths[name] and asset_paths[name].is_file()}
    if cases_path and cases_path.is_file():
        verified_fields.add("dataset_sha256")
    verified_fields.add("predictions_sha256")
    verified_fields.update({
        "producer_head_sha",
        "producer_base_sha",
        "cases_sha256",
        "frozen_cases_complete",
        "case_prediction_sets_equal",
        "resource_bundle_policy_valid",
        "repetition_policy_valid",
    })
    if working_tree_clean:
        verified_fields.add("working_tree_policy_valid")
    validation = evaluate_reproducibility_completeness(
        bundle.to_dict(), verified_fields=verified_fields
    )
    if execution_class == "formal" and not validation["complete"]:
        raise ValueError(
            "formal bundle provenance is incomplete: "
            f"{validation['missing_fields'] + validation['invalid_fields']}"
        )
    data = bundle.to_dict()
    data["provenance_validation"] = validation
    data["reproducibility_complete"] = validation["complete"]
    return FrozenPredictionBundle.from_dict(data)


def export_frozen_predictions(
    *,
    predictions: str | Path | None = None,
    run_manifest: str | Path | None = None,
    output: str | Path | None = None,
    cases: str | Path | None = None,
    capabilities: str | Path | None = None,
    runtime_config: str | Path | None = None,
    provider_catalog: str | Path | None = None,
    prompt_source: str | Path | None = None,
    resource_bundle_manifest: str | Path | None = None,
    resource_bundle_status: str | None = None,
    working_tree_clean_manifest: str | Path | None = None,
    bundle_id: str | None = None,
    execution_class: str | None = None,
) -> Path:
    manifest_payload: dict[str, Any] | None = None
    producer_head_sha: str | None = None
    producer_base_sha: str | None = None
    working_tree_clean_override: bool | None = None
    if run_manifest is not None:
        manifest_payload = validate_run_provenance_manifest(run_manifest)
        resolved = manifest_payload["_resolved_paths"]

        def bind_path(
            explicit: str | Path | None, manifest_field: str, label: str
        ) -> Path:
            manifest_path = Path(resolved[manifest_field])
            if explicit is not None and Path(explicit).resolve() != manifest_path.resolve():
                raise ValueError(
                    f"--run-manifest conflicts with explicit {label}: {explicit}"
                )
            return manifest_path

        predictions = bind_path(predictions, "predictions_path", "predictions")
        cases = bind_path(cases, "cases_path", "cases")
        capabilities = bind_path(
            capabilities, "capability_manifest_path", "capabilities"
        )
        runtime_config = bind_path(
            runtime_config, "effective_runtime_config_path", "runtime-config"
        )
        provider_catalog = bind_path(
            provider_catalog, "provider_catalog_path", "provider-catalog"
        )
        prompt_source = bind_path(
            prompt_source, "prompt_manifest_path", "prompt-source"
        )
        resource_bundle_manifest = bind_path(
            resource_bundle_manifest,
            "resource_bundle_manifest_path",
            "resource-bundle-manifest",
        )
        manifest_resource_status = str(manifest_payload["resource_bundle_status"])
        if (
            resource_bundle_status is not None
            and resource_bundle_status != manifest_resource_status
        ):
            raise ValueError(
                "--run-manifest conflicts with explicit resource-bundle-status"
            )
        resource_bundle_status = manifest_resource_status
        if working_tree_clean_manifest is not None:
            raise ValueError(
                "--run-manifest conflicts with explicit working-tree-clean-manifest"
            )
        manifest_execution_class = str(
            manifest_payload.get("execution_class") or "development"
        )
        if execution_class is not None and execution_class != manifest_execution_class:
            raise ValueError("--run-manifest conflicts with explicit execution-class")
        execution_class = manifest_execution_class
        producer_head_sha = str(manifest_payload["producer_head_sha"])
        producer_base_sha = str(manifest_payload["producer_base_sha"])
        working_tree_clean_override = bool(manifest_payload["working_tree_clean"])
    if predictions is None:
        raise ValueError("predictions or --run-manifest is required")
    selected_execution_class = execution_class or "development"
    bundle = build_bundle_from_predictions(
        predictions_path=Path(predictions),
        cases_path=Path(cases) if cases else None,
        capability_manifest=Path(capabilities) if capabilities else None,
        runtime_config=Path(runtime_config) if runtime_config else None,
        provider_catalog=Path(provider_catalog) if provider_catalog else None,
        prompt_source=Path(prompt_source) if prompt_source else None,
        resource_bundle_manifest=Path(resource_bundle_manifest) if resource_bundle_manifest else None,
        resource_bundle_status=resource_bundle_status,
        working_tree_clean_manifest=Path(working_tree_clean_manifest) if working_tree_clean_manifest else None,
        bundle_id=bundle_id,
        execution_class=selected_execution_class,
        producer_head_sha=producer_head_sha,
        producer_base_sha=producer_base_sha,
        working_tree_clean_override=working_tree_clean_override,
    )
    if manifest_payload is not None:
        if bundle.execution_class not in {"development", "formal"}:
            raise ValueError("run provenance cannot export a fixture bundle")
        if bundle.placeholder_fields:
            raise ValueError("run provenance export produced placeholder fields")
        if not bundle.reproducibility_complete:
            raise ValueError("run provenance export is not reproducibility-complete")
    out_dir = Path(output) if output else DEFAULT_OUTPUT
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{bundle.bundle_id}.json"
    write_bundle(target, bundle)
    write_json(out_dir / f"{bundle.bundle_id}.export_manifest.json", {
        "schema_version": "internal-frozen-export-manifest-v2",
        "bundle_path": target.as_posix(),
        "execution_class": bundle.execution_class,
        "placeholder_fields": list(bundle.placeholder_fields),
        "provenance_validation": bundle.provenance_validation,
        "reproducibility_complete": bundle.reproducibility_complete,
        "created_at": bundle.created_at,
    })
    return target


def main(argv: list[str] | None = None) -> int:
    refuse_forbidden_imports()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions")
    parser.add_argument("--run-manifest")
    parser.add_argument("--cases")
    parser.add_argument("--capabilities")
    parser.add_argument("--runtime-config")
    parser.add_argument("--provider-catalog")
    parser.add_argument("--prompt-source")
    parser.add_argument("--resource-bundle-manifest")
    parser.add_argument("--resource-bundle-status", choices=("present", "not_applicable", "placeholder"))
    parser.add_argument("--working-tree-clean-manifest")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--bundle-id")
    parser.add_argument("--execution-class", choices=("fixture", "development", "formal"))
    args = parser.parse_args(argv)
    print(export_frozen_predictions(
        predictions=args.predictions,
        run_manifest=args.run_manifest,
        output=args.output,
        cases=args.cases,
        capabilities=args.capabilities,
        runtime_config=args.runtime_config,
        provider_catalog=args.provider_catalog,
        prompt_source=args.prompt_source,
        resource_bundle_manifest=args.resource_bundle_manifest,
        resource_bundle_status=args.resource_bundle_status,
        working_tree_clean_manifest=args.working_tree_clean_manifest,
        bundle_id=args.bundle_id,
        execution_class=args.execution_class,
    ).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
