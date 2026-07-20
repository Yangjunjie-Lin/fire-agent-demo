#!/usr/bin/env python3
"""Build an offline, provenance-complete development export contract fixture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = REPO_ROOT / "src"
for candidate in (REPO_ROOT, SRC_ROOT):
    if str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter import (  # noqa: E402
    build_llm_agent_brain_messages,
    canonical_messages_sha256,
)
from fire_agent_demo.shared.evaluation_contracts import sha256_file  # noqa: E402
from fire_agent_demo.shared.resources import load_resource_bundle  # noqa: E402
from scripts.evaluation.internal._live_common import utc_now, write_json  # noqa: E402
from scripts.evaluation.internal.run_provenance import (  # noqa: E402
    EFFECTIVE_RUNTIME_SCHEMA,
    artifact_path,
    build_prompt_manifest,
    build_resource_bundle_manifest,
    read_jsonl,
    write_run_provenance_manifest,
)


DEFAULT_SOURCE = (
    REPO_ROOT
    / "tests/fixtures/live_model_evaluation/predictions/fixture_run/predictions.jsonl"
)
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs/evaluation/internal/predictions/offline_development_contract"
)


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=False, capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows
        ),
        encoding="utf-8",
    )


def build_fixture(output_dir: str | Path = DEFAULT_OUTPUT) -> Path:
    run_dir = Path(output_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    source_rows = read_jsonl(DEFAULT_SOURCE)
    cases = [dict(row.get("input_case") or {}) for row in source_rows]
    if not cases or any(not case.get("case_id") for case in cases):
        raise ValueError("offline provenance fixture source lacks canonical cases")

    predictions: list[dict[str, Any]] = []
    prompt_records: list[dict[str, Any]] = []
    for row, case in zip(source_rows, cases):
        messages = build_llm_agent_brain_messages(decision_envelope=case)
        prompt_sha = canonical_messages_sha256(messages)
        prediction = {**row, "prompt_sha256": prompt_sha}
        predictions.append(prediction)
        prompt_records.append(
            {
                "case_id": str(row["case_id"]),
                "model": str(row["model"]),
                "variant": str(row["variant"]),
                "repetition": int(row.get("repetition") or 1),
                "prompt_sha256": prompt_sha,
            }
        )

    predictions_path = run_dir / "predictions.jsonl"
    cases_path = run_dir / "cases.jsonl"
    _write_jsonl(predictions_path, predictions)
    _write_jsonl(cases_path, cases)

    adapter_source = (
        REPO_ROOT
        / "src/fire_agent_demo/runtime/stages/decision/agent_brain/llm_adapter.py"
    )
    capability_path = run_dir / "capability_manifest.json"
    capability_profile_id = "offline-contract:fixture-model:medium"
    write_json(
        capability_path,
        {
            "schema_version": "offline-development-capability-manifest-v1",
            "records": [
                {
                    "model_requested": "fixture-model",
                    "variant_requested": "medium",
                    "supported": True,
                    "adapter": "mock",
                    "capability_profile_id": capability_profile_id,
                    "protocol": "in_process",
                }
            ],
        },
    )
    provider_path = run_dir / "provider_catalog.json"
    write_json(
        provider_path,
        {
            "schema_version": "offline-development-provider-catalog-v1",
            "provider": {
                "provider_id": "offline_contract_mock",
                "adapter": "mock",
                "endpoint_label": "in_process_mock",
                "adapter_source_path": artifact_path(adapter_source),
                "adapter_source_sha256": sha256_file(adapter_source),
            },
        },
    )
    effective_path = run_dir / "effective_runtime_config.json"
    write_json(
        effective_path,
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
                    "capability_profile_id": capability_profile_id,
                    "endpoint_label": "in_process_mock",
                    "endpoint_sha256": sha256_file(adapter_source),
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
            "created_at": utc_now(),
        },
    )
    prompt_path = run_dir / "agent_brain_prompt_manifest.json"
    write_json(prompt_path, build_prompt_manifest(prompt_records=prompt_records))

    resource_bundle = load_resource_bundle()
    resource_path = run_dir / "resource_bundle_manifest.json"
    write_json(
        resource_path,
        build_resource_bundle_manifest(
            resource_bundle=resource_bundle,
            cases_path=cases_path,
            cases=cases,
        ),
    )
    working_tree_clean = _git("status", "--porcelain") == ""
    return_path = run_dir / "run_provenance_manifest.json"
    write_run_provenance_manifest(
        target=return_path,
        run_id="offline_development_contract",
        predictions_path=predictions_path,
        cases_path=cases_path,
        cases=cases,
        capability_manifest_path=capability_path,
        effective_runtime_config_path=effective_path,
        provider_catalog_path=provider_path,
        prompt_manifest_path=prompt_path,
        resource_bundle_manifest_path=resource_path,
        resource_bundle_status="present",
        working_tree_clean=working_tree_clean,
        extra={
            "execution_class": "development",
            "models": ["fixture-model"],
            "variants": ["medium"],
            "case_ids": [str(case["case_id"]) for case in cases],
            "repetitions": 1,
            "fixture_kind": "offline_development_export_contract",
            "provider_identity_verified": False,
        },
    )
    return return_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args(argv)
    print(build_fixture(args.output_dir).as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
