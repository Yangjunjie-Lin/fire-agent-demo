"""Build and verify complete provenance for Internal live prediction runs."""

from __future__ import annotations

import json
from pathlib import Path, PurePath
import subprocess
from typing import Any, Mapping, Sequence

from fire_agent_demo.shared.evaluation_contracts import sha256_file, sha256_json
from scripts.evaluation.internal._live_common import utc_now, write_json


REPO_ROOT = Path(__file__).resolve().parents[3]
RUN_PROVENANCE_SCHEMA = "internal-live-run-provenance-v1"
EFFECTIVE_RUNTIME_SCHEMA = "internal-effective-runtime-config-v1"
PROMPT_MANIFEST_SCHEMA = "agent-brain-prompt-manifest-v1"
RESOURCE_MANIFEST_SCHEMA = "internal-resource-bundle-manifest-v1"

_RUN_ASSETS = {
    "predictions_path": "predictions_sha256",
    "cases_path": "cases_file_sha256",
    "capability_manifest_path": "capability_manifest_sha256",
    "effective_runtime_config_path": "effective_runtime_config_sha256",
    "provider_catalog_path": "provider_catalog_sha256",
    "prompt_manifest_path": "prompt_manifest_sha256",
    "resource_bundle_manifest_path": "resource_bundle_manifest_sha256",
}
_EFFECTIVE_REQUIRED = {
    "adapter",
    "provider_id",
    "model",
    "reasoning_effort",
    "request_protocol",
    "token_limit_parameter",
    "max_tokens",
    "max_completion_tokens",
    "temperature",
    "store_requested",
    "capability_profile_id",
    "endpoint_label",
    "endpoint_sha256",
    "timeouts",
    "max_retries",
    "stream",
}
_SENSITIVE_KEY_PARTS = (
    "api_key",
    "authorization",
    "raw_secret",
    "base_url",
    "provider_error_body",
)


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"JSONL row is not an object: {path}")
        rows.append(value)
    return rows


def artifact_path(path: str | Path) -> str:
    resolved = Path(path).resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.as_posix()


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, check=False, capture_output=True, text=True
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _record_id(record: Mapping[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = record.get(key)
        if value:
            return str(value)
    return None


def build_resource_bundle_manifest(
    *,
    resource_bundle: Any,
    cases_path: str | Path,
    cases: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Describe the files and identifiers actually loaded by the pipeline."""

    files: list[dict[str, str]] = []
    seen: set[Path] = set()

    def add(path: Path | None, resource_type: str) -> None:
        if path is None or not path.is_file():
            return
        resolved = path.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        files.append(
            {
                "path": artifact_path(resolved),
                "sha256": sha256_file(resolved),
                "resource_type": resource_type,
            }
        )

    config = getattr(resource_bundle, "config", None)
    add(getattr(config, "source_path", None), "resource_catalog")
    for path in getattr(resource_bundle, "rule_files", ()):
        add(Path(path), "rule")
    add(getattr(resource_bundle, "evidence_file", None), "evidence")
    add(getattr(resource_bundle, "triple_file", None), "knowledge_graph")

    has_dynamic_state = any(
        bool(case.get("dynamic_snapshots") or case.get("dynamic_state"))
        for case in cases
    )
    if has_dynamic_state:
        add(Path(cases_path), "dynamic_state")

    manifest = dict(getattr(resource_bundle, "manifest", {}) or {})
    resource_sha = str(manifest.get("resource_bundle_sha256") or "")
    if len(resource_sha) != 64 or resource_sha == "0" * 64:
        raise ValueError("loaded resource bundle has no real fingerprint")

    rule_ids = sorted(
        filter(
            None,
            (
                _record_id(item, "rule_id", "action_id", "id")
                for item in getattr(resource_bundle, "rule_records", ())
                if isinstance(item, Mapping)
            ),
        )
    )
    evidence_ids = sorted(
        filter(
            None,
            (
                _record_id(item, "chunk_id", "evidence_chunk_id", "id")
                for item in getattr(resource_bundle, "evidence_chunks", ())
                if isinstance(item, Mapping)
            ),
        )
    )
    graph_ids = sorted(
        filter(
            None,
            (
                _record_id(item, "triple_id", "id")
                for item in getattr(resource_bundle, "kg_triples", ())
                if isinstance(item, Mapping)
            ),
        )
    )
    paths_by_type = {
        kind: [item["path"] for item in files if item["resource_type"] == kind]
        for kind in {item["resource_type"] for item in files}
    }
    return {
        "schema_version": RESOURCE_MANIFEST_SCHEMA,
        "resource_bundle_status": "present",
        "resource_files": files,
        "resource_ids": {
            "bundle_id": str(manifest.get("bundle_id") or ""),
            "rule_ids": rule_ids,
            "evidence_ids": evidence_ids,
            "knowledge_graph_ids": graph_ids,
        },
        "resource_sha256": resource_sha,
        "rule_sources": paths_by_type.get("rule", []),
        "evidence_sources": paths_by_type.get("evidence", []),
        "state_sources": paths_by_type.get("dynamic_state", []),
        "catalog_sources": paths_by_type.get("resource_catalog", []),
        "created_at": utc_now(),
    }


def canonical_manifest_sha256(payload: Mapping[str, Any], field: str) -> str:
    return sha256_json({key: value for key, value in payload.items() if key != field})


def build_prompt_manifest(
    *, prompt_records: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    builder = (
        REPO_ROOT
        / "src/fire_agent_demo/runtime/stages/decision/agent_brain/llm_adapter.py"
    )
    output_schema = (
        REPO_ROOT / "schemas/agent_brain_v3/llm_agent_decision.schema.json"
    )
    records = [dict(item) for item in prompt_records]
    for record in records:
        value = str(record.get("prompt_sha256") or "")
        if len(value) != 64 or value == "0" * 64:
            raise ValueError("prompt record does not contain an actual transport prompt SHA")
    payload: dict[str, Any] = {
        "schema_version": PROMPT_MANIFEST_SCHEMA,
        "prompt_builder_module": (
            "fire_agent_demo.runtime.stages.decision.agent_brain.llm_adapter."
            "build_llm_agent_brain_messages"
        ),
        "prompt_source_files": [
            {"path": artifact_path(builder), "sha256": sha256_file(builder)}
        ],
        "output_schema_path": artifact_path(output_schema),
        "output_schema_sha256": sha256_file(output_schema),
        "case_prompt_records": records,
    }
    payload["canonical_prompt_manifest_sha256"] = canonical_manifest_sha256(
        payload, "canonical_prompt_manifest_sha256"
    )
    return payload


def write_run_provenance_manifest(
    *,
    target: str | Path,
    run_id: str,
    predictions_path: str | Path,
    cases_path: str | Path,
    cases: Sequence[Mapping[str, Any]],
    capability_manifest_path: str | Path,
    effective_runtime_config_path: str | Path,
    provider_catalog_path: str | Path,
    prompt_manifest_path: str | Path,
    resource_bundle_manifest_path: str | Path,
    resource_bundle_status: str,
    working_tree_clean: bool,
    extra: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    head = _git("rev-parse", "HEAD")
    base = _git("merge-base", "HEAD", "origin/develop") or _git(
        "merge-base", "HEAD", "develop"
    )
    if len(head) != 40 or len(base) != 40:
        raise ValueError("producer Git provenance is unavailable")
    paths = {
        "predictions_path": Path(predictions_path),
        "cases_path": Path(cases_path),
        "capability_manifest_path": Path(capability_manifest_path),
        "effective_runtime_config_path": Path(effective_runtime_config_path),
        "provider_catalog_path": Path(provider_catalog_path),
        "prompt_manifest_path": Path(prompt_manifest_path),
        "resource_bundle_manifest_path": Path(resource_bundle_manifest_path),
    }
    for name, path in paths.items():
        if not path.is_file():
            raise FileNotFoundError(f"missing run provenance asset {name}: {path}")
    payload: dict[str, Any] = {
        "schema_version": RUN_PROVENANCE_SCHEMA,
        "run_id": run_id,
        "producer_head_sha": head,
        "producer_base_sha": base,
        "predictions_path": artifact_path(paths["predictions_path"]),
        "predictions_sha256": sha256_file(paths["predictions_path"]),
        "cases_path": artifact_path(paths["cases_path"]),
        "cases_file_sha256": sha256_file(paths["cases_path"]),
        "canonical_cases_sha256": sha256_json(list(cases)),
        "capability_manifest_path": artifact_path(paths["capability_manifest_path"]),
        "capability_manifest_sha256": sha256_file(paths["capability_manifest_path"]),
        "effective_runtime_config_path": artifact_path(
            paths["effective_runtime_config_path"]
        ),
        "effective_runtime_config_sha256": sha256_file(
            paths["effective_runtime_config_path"]
        ),
        "provider_catalog_path": artifact_path(paths["provider_catalog_path"]),
        "provider_catalog_sha256": sha256_file(paths["provider_catalog_path"]),
        "prompt_manifest_path": artifact_path(paths["prompt_manifest_path"]),
        "prompt_manifest_sha256": sha256_file(paths["prompt_manifest_path"]),
        "resource_bundle_status": resource_bundle_status,
        "resource_bundle_manifest_path": artifact_path(
            paths["resource_bundle_manifest_path"]
        ),
        "resource_bundle_manifest_sha256": sha256_file(
            paths["resource_bundle_manifest_path"]
        ),
        "working_tree_clean": bool(working_tree_clean),
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "created_at": utc_now(),
    }
    payload.update(dict(extra or {}))
    write_json(target, payload)
    return payload


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _resolve_asset(value: Any, *, manifest_dir: Path, field: str) -> Path:
    text = str(value or "").strip()
    if not text:
        raise ValueError(f"run manifest missing {field}")
    if ".." in PurePath(text.replace("\\", "/")).parts:
        raise ValueError(f"run manifest path escape rejected for {field}")
    raw = Path(text)
    if raw.is_absolute():
        resolved = raw.resolve()
    else:
        repo_candidate = (REPO_ROOT / raw).resolve()
        local_candidate = (manifest_dir / raw).resolve()
        resolved = repo_candidate if repo_candidate.is_file() else local_candidate
    allowed = (REPO_ROOT.resolve(), manifest_dir.resolve())
    if not any(_is_within(resolved, root) for root in allowed):
        raise ValueError(f"run manifest path escape rejected for {field}: {text}")
    if not resolved.is_file():
        raise FileNotFoundError(f"run manifest asset does not exist for {field}: {text}")
    return resolved


def _assert_sha(path: Path, expected: Any, *, field: str) -> None:
    actual = sha256_file(path)
    if str(expected or "").lower() != actual:
        raise ValueError(
            f"run manifest SHA mismatch for {field}: expected {expected}, got {actual}"
        )


def _sensitive_key_hits(value: Any, *, prefix: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(value, Mapping):
        for key, nested in value.items():
            name = str(key).lower()
            location = f"{prefix}.{key}" if prefix else str(key)
            if any(part in name for part in _SENSITIVE_KEY_PARTS):
                hits.append(location)
            hits.extend(_sensitive_key_hits(nested, prefix=location))
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            hits.extend(_sensitive_key_hits(nested, prefix=f"{prefix}[{index}]"))
    return hits


def validate_run_provenance_manifest(path: str | Path) -> dict[str, Any]:
    manifest_path = Path(path).resolve()
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("run provenance manifest must be an object")
    if payload.get("schema_version") != RUN_PROVENANCE_SCHEMA:
        raise ValueError("unsupported run provenance manifest schema")
    if payload.get("working_tree_clean") is not True:
        raise ValueError("development run provenance requires working_tree_clean=true")
    if payload.get("real_world_execution_allowed") is not False:
        raise ValueError("run provenance must prohibit real-world execution")
    if payload.get("allow_persist") is not False:
        raise ValueError("run provenance must prohibit persistence")
    for field in ("producer_head_sha", "producer_base_sha"):
        value = str(payload.get(field) or "").lower()
        if len(value) != 40 or any(ch not in "0123456789abcdef" for ch in value):
            raise ValueError(f"run provenance has invalid {field}")
    current_head = _git("rev-parse", "HEAD")
    if current_head and payload["producer_head_sha"] != current_head:
        raise ValueError("run provenance producer_head_sha does not match current HEAD")

    resolved: dict[str, Path] = {}
    for path_field, sha_field in _RUN_ASSETS.items():
        asset = _resolve_asset(
            payload.get(path_field), manifest_dir=manifest_path.parent, field=path_field
        )
        _assert_sha(asset, payload.get(sha_field), field=sha_field)
        resolved[path_field] = asset

    cases = read_jsonl(resolved["cases_path"])
    if sha256_json(cases) != payload.get("canonical_cases_sha256"):
        raise ValueError("run manifest canonical cases SHA mismatch")
    predictions = read_jsonl(resolved["predictions_path"])
    if not predictions:
        raise ValueError("run manifest predictions file is empty")

    effective = json.loads(
        resolved["effective_runtime_config_path"].read_text(encoding="utf-8")
    )
    if not isinstance(effective, dict) or effective.get("schema_version") != EFFECTIVE_RUNTIME_SCHEMA:
        raise ValueError("invalid effective runtime config manifest")
    sensitive_hits = _sensitive_key_hits(effective)
    if sensitive_hits:
        raise ValueError(f"effective runtime config contains sensitive fields: {sensitive_hits}")
    profiles = effective.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("effective runtime config requires at least one profile")
    for profile in profiles:
        if not isinstance(profile, Mapping) or not _EFFECTIVE_REQUIRED.issubset(profile):
            raise ValueError("effective runtime config profile is incomplete")
        if profile.get("store_requested") is not False:
            raise ValueError("effective runtime config must request store=false")

    prompt = json.loads(resolved["prompt_manifest_path"].read_text(encoding="utf-8"))
    if not isinstance(prompt, dict) or prompt.get("schema_version") != PROMPT_MANIFEST_SCHEMA:
        raise ValueError("invalid Agent Brain prompt manifest")
    expected_prompt_sha = canonical_manifest_sha256(
        prompt, "canonical_prompt_manifest_sha256"
    )
    if prompt.get("canonical_prompt_manifest_sha256") != expected_prompt_sha:
        raise ValueError("Agent Brain prompt manifest canonical SHA mismatch")
    prompt_assets = list(prompt.get("prompt_source_files") or []) + [
        {
            "path": prompt.get("output_schema_path"),
            "sha256": prompt.get("output_schema_sha256"),
        }
    ]
    for index, item in enumerate(prompt_assets):
        if not isinstance(item, Mapping):
            raise ValueError("prompt manifest source record must be an object")
        source = _resolve_asset(
            item.get("path"),
            manifest_dir=resolved["prompt_manifest_path"].parent,
            field=f"prompt_source_files[{index}].path",
        )
        _assert_sha(source, item.get("sha256"), field=f"prompt_source_files[{index}].sha256")
    prompt_records = {
        (
            str(item.get("case_id") or ""),
            str(item.get("model") or ""),
            str(item.get("variant") or ""),
            int(item.get("repetition") or 1),
        ): str(item.get("prompt_sha256") or "")
        for item in prompt.get("case_prompt_records") or []
        if isinstance(item, Mapping)
    }
    prediction_records = {
        (
            str(item.get("case_id") or ""),
            str(item.get("model") or ""),
            str(item.get("variant") or ""),
            int(item.get("repetition") or 1),
        ): str(item.get("prompt_sha256") or "")
        for item in predictions
    }
    if not prompt_records or prompt_records != prediction_records:
        raise ValueError("prompt manifest records do not match prediction transport prompts")
    if any(len(value) != 64 or value == "0" * 64 for value in prompt_records.values()):
        raise ValueError("prompt manifest contains invalid prompt SHA")

    resource = json.loads(
        resolved["resource_bundle_manifest_path"].read_text(encoding="utf-8")
    )
    if not isinstance(resource, dict) or resource.get("schema_version") != RESOURCE_MANIFEST_SCHEMA:
        raise ValueError("invalid resource bundle manifest")
    status = str(resource.get("resource_bundle_status") or "")
    if status != str(payload.get("resource_bundle_status") or ""):
        raise ValueError("resource bundle status mismatch")
    resource_files = resource.get("resource_files")
    if not isinstance(resource_files, list):
        raise ValueError("resource bundle manifest requires resource_files")
    if status == "present" and not resource_files:
        raise ValueError("present resource bundle requires actual resource files")
    if status not in {"present", "not_applicable"}:
        raise ValueError("run provenance resource bundle status is invalid")
    resource_sha = str(resource.get("resource_sha256") or "")
    if status == "present" and (len(resource_sha) != 64 or resource_sha == "0" * 64):
        raise ValueError("present resource bundle requires a non-zero fingerprint")
    if status == "not_applicable" and resource_files:
        raise ValueError("not_applicable resource bundle cannot list loaded files")
    for index, item in enumerate(resource_files):
        if not isinstance(item, Mapping):
            raise ValueError("resource file record must be an object")
        source = _resolve_asset(
            item.get("path"),
            manifest_dir=resolved["resource_bundle_manifest_path"].parent,
            field=f"resource_files[{index}].path",
        )
        _assert_sha(source, item.get("sha256"), field=f"resource_files[{index}].sha256")

    return {**payload, "_resolved_paths": resolved}


__all__ = [
    "EFFECTIVE_RUNTIME_SCHEMA",
    "PROMPT_MANIFEST_SCHEMA",
    "RESOURCE_MANIFEST_SCHEMA",
    "RUN_PROVENANCE_SCHEMA",
    "artifact_path",
    "build_prompt_manifest",
    "build_resource_bundle_manifest",
    "read_jsonl",
    "validate_run_provenance_manifest",
    "write_run_provenance_manifest",
]
