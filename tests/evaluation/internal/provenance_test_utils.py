from __future__ import annotations

import json
from pathlib import Path

from fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter import (
    build_llm_agent_brain_messages,
    canonical_messages_sha256,
)
from fire_agent_demo.shared.evaluation_contracts import sha256_file
from scripts.evaluation.internal._live_common import write_json
from scripts.evaluation.internal.run_provenance import (
    EFFECTIVE_RUNTIME_SCHEMA,
    RESOURCE_MANIFEST_SCHEMA,
    build_prompt_manifest,
    write_run_provenance_manifest,
)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def build_run_manifest(tmp_path: Path) -> Path:
    case = {
        "case_id": "PROVENANCE_001",
        "input": {"scenario": "Synthetic offline provenance contract."},
    }
    prompt_sha = canonical_messages_sha256(
        build_llm_agent_brain_messages(decision_envelope=case)
    )
    prediction = {
        "case_id": case["case_id"],
        "model": "fixture-model",
        "variant": "medium",
        "repetition": 1,
        "input_case": case,
        "prompt_sha256": prompt_sha,
        "external_prediction": {
            "actual_output": "offline contract",
            "structured_prediction": {"real_world_execution_allowed": False},
        },
        "real_world_execution_allowed": False,
        "allow_persist": False,
    }
    predictions = tmp_path / "predictions.jsonl"
    cases = tmp_path / "cases.jsonl"
    _write_jsonl(predictions, [prediction])
    _write_jsonl(cases, [case])

    capability = tmp_path / "capability_manifest.json"
    provider = tmp_path / "provider_catalog.json"
    effective = tmp_path / "effective_runtime_config.json"
    prompt = tmp_path / "agent_brain_prompt_manifest.json"
    resource = tmp_path / "resource_bundle_manifest.json"
    resource_file = tmp_path / "rule.jsonl"
    resource_file.write_text('{"rule_id":"RULE_TEST"}\n', encoding="utf-8")
    write_json(
        capability,
        {
            "records": [
                {
                    "model_requested": "fixture-model",
                    "variant_requested": "medium",
                    "supported": True,
                }
            ]
        },
    )
    write_json(
        provider,
        {
            "provider": {
                "provider_id": "offline_contract_mock",
                "adapter": "mock",
            }
        },
    )
    write_json(
        effective,
        {
            "schema_version": EFFECTIVE_RUNTIME_SCHEMA,
            "profiles": [
                {
                    "adapter": "mock",
                    "provider_id": "offline_contract_mock",
                    "model": "fixture-model",
                    "reasoning_effort": "medium",
                    "request_protocol": "in_process",
                    "token_limit_parameter": "max_tokens",
                    "max_tokens": 1200,
                    "max_completion_tokens": None,
                    "temperature": 0.0,
                    "store_requested": False,
                    "capability_profile_id": "offline:fixture-model:medium",
                    "endpoint_label": "in_process_mock",
                    "endpoint_sha256": sha256_file(resource_file),
                    "timeouts": {
                        "connect_seconds": 1.0,
                        "read_seconds": 1.0,
                        "write_seconds": 1.0,
                    },
                    "max_retries": 0,
                    "stream": False,
                }
            ],
            "real_world_execution_allowed": False,
            "allow_persist": False,
        },
    )
    write_json(
        prompt,
        build_prompt_manifest(
            prompt_records=[
                {
                    "case_id": case["case_id"],
                    "model": "fixture-model",
                    "variant": "medium",
                    "repetition": 1,
                    "prompt_sha256": prompt_sha,
                }
            ]
        ),
    )
    write_json(
        resource,
        {
            "schema_version": RESOURCE_MANIFEST_SCHEMA,
            "resource_bundle_status": "present",
            "resource_files": [
                {
                    "path": resource_file.as_posix(),
                    "sha256": sha256_file(resource_file),
                    "resource_type": "rule",
                }
            ],
            "resource_ids": {"rule_ids": ["RULE_TEST"]},
            "resource_sha256": sha256_file(resource_file),
            "rule_sources": [resource_file.as_posix()],
            "evidence_sources": [],
            "state_sources": [],
            "catalog_sources": [],
            "created_at": "2026-07-20T00:00:00Z",
        },
    )
    manifest = tmp_path / "run_provenance_manifest.json"
    write_run_provenance_manifest(
        target=manifest,
        run_id="offline_contract",
        predictions_path=predictions,
        cases_path=cases,
        cases=[case],
        capability_manifest_path=capability,
        effective_runtime_config_path=effective,
        provider_catalog_path=provider,
        prompt_manifest_path=prompt,
        resource_bundle_manifest_path=resource,
        resource_bundle_status="present",
        working_tree_clean=True,
        extra={
            "execution_class": "development",
            "models": ["fixture-model"],
            "variants": ["medium"],
            "case_ids": [case["case_id"]],
            "repetitions": 1,
        },
    )
    return manifest
