"""Formal method run manifest for firebench-interop-v1 controlled comparison."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "firebench-interop-v1"


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(payload: Any) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def is_mock_method_run(
    *,
    method_id: str,
    model_id: str | None,
    agent_brain_mode: str | None = None,
    protocol: str | None = None,
    prediction_path: Path | None = None,
) -> tuple[bool, str | None]:
    """Return (is_mock, reason)."""
    if model_id and "mock" in model_id.lower():
        return True, "mock_model_id"
    if agent_brain_mode and agent_brain_mode.lower() == "llm_mock":
        return True, "mock_agent_brain_mode"
    if protocol and "mock" in protocol.lower():
        return True, "mock_protocol"
    if prediction_path:
        text = str(prediction_path).replace("\\", "/")
        if "/fixtures/" in text or "dummy" in text.lower():
            return True, "fixture_prediction_path"
    return False, None


def build_method_run_manifest(
    *,
    method_id: str,
    split: str,
    resource_track: str,
    evaluation_track: str,
    model_id: str | None,
    temperature: float | None,
    max_tokens: int | None,
    seed: int | None,
    runner_bundle_sha: str | None,
    evaluator_bundle_sha: str | None,
    gold_file_sha256: str | None,
    prediction_schema_sha: str | None,
    corpus_sha: str | None,
    source_commit_sha: str,
    paid_api_used: bool = False,
    real_world_execution_allowed: bool = False,
    agent_brain_mode: str | None = None,
    formal_result: bool = False,
    rankable: bool = False,
    unrankable_reason: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    model_control = {
        "model_id": model_id,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "seed": seed,
    }
    manifest: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "method_id": method_id,
        "model_id": model_id,
        "agent_brain_mode": agent_brain_mode,
        "evaluation_track": evaluation_track,
        "resource_track": resource_track,
        "split": split,
        "model_control": model_control,
        "runner_bundle_sha": runner_bundle_sha,
        "evaluator_bundle_sha": evaluator_bundle_sha,
        "gold_file_sha256": gold_file_sha256,
        "prediction_schema_sha": prediction_schema_sha,
        "corpus_sha": corpus_sha,
        "method_config_sha": sha256_json(model_control),
        "source_commit_sha": source_commit_sha,
        "paid_api_used": paid_api_used,
        "real_world_execution_allowed": real_world_execution_allowed,
        "formal_result": formal_result,
        "rankable": rankable,
        "unrankable_reason": unrankable_reason,
    }
    if extra:
        manifest.update(extra)
    return manifest


def write_method_run_manifest(path: Path, manifest: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def load_method_run_manifest(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"method run manifest must be an object: {path}")
    return payload


def controlled_metadata_complete(manifest: dict[str, Any]) -> tuple[bool, str | None]:
    if manifest.get("formal_result") is False:
        return False, manifest.get("unrankable_reason") or "not_formal"
    is_mock, reason = is_mock_method_run(
        method_id=str(manifest.get("method_id") or ""),
        model_id=manifest.get("model_id"),
        agent_brain_mode=manifest.get("agent_brain_mode"),
    )
    if is_mock:
        return False, reason or "mock_or_fixture_result"
    if manifest.get("resource_track") not in {"closed_book", "shared_corpus"}:
        return True, None
    control = manifest.get("model_control") if isinstance(manifest.get("model_control"), dict) else {}
    required = ("model_id", "temperature", "max_tokens", "seed")
    missing = [key for key in required if control.get(key) is None]
    if missing:
        return False, f"missing_controlled_metadata:{','.join(missing)}"
    return True, None
