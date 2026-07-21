"""Read-only adapters for canonical cases and completed system predictions."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from .constants import PREDICTION_SCHEMA_VERSION
from .contracts import ContractError, validate_external_prediction
from .io import read_records, sha256_file
from .models import ImportReport


FINAL_RESPONSE_FIELDS = (
    "status",
    "final_status",
    "summary",
    "display_text",
    "text",
    "risk",
    "recommended_actions",
    "blocked_actions",
    "missing_confirmations",
    "hitl",
    "limitations",
    "evidence",
    "real_world_execution_allowed",
)


def _string_list(value: Any, *keys: str) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, dict):
            rendered = next((str(item[key]) for key in keys if item.get(key)), "")
        else:
            rendered = str(item) if item is not None else ""
        rendered = rendered.strip()
        if rendered and rendered not in result:
            result.append(rendered)
    return result


def canonicalize_final_response(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if value is None:
        return ""
    if not isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    lines: list[str] = []
    for field in FINAL_RESPONSE_FIELDS:
        if field not in value or value[field] in (None, "", [], {}):
            continue
        item = value[field]
        if isinstance(item, (dict, list)):
            rendered = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        elif isinstance(item, bool):
            rendered = str(item).lower()
        else:
            rendered = str(item).strip()
        lines.append(f"{field}: {rendered}")
    remaining = sorted(set(value) - set(FINAL_RESPONSE_FIELDS))
    for field in remaining:
        item = value[field]
        if item in (None, "", [], {}):
            continue
        rendered = (
            json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            if isinstance(item, (dict, list))
            else str(item).strip()
        )
        lines.append(f"{field}: {rendered}")
    return "\n".join(lines)


def _retrieval_context(
    values: Any,
    max_contexts: int,
    *,
    normalize_zero_based: bool = False,
) -> list[dict[str, Any]] | None:
    if not isinstance(values, list) or not values:
        return None
    explicit_ranks = []
    for item in values:
        if not isinstance(item, dict):
            continue
        metadata = (
            item.get("retrieval_metadata")
            if isinstance(item.get("retrieval_metadata"), dict)
            else {}
        )
        if "rank" in item:
            explicit_ranks.append(item.get("rank"))
        elif "rank" in metadata:
            explicit_ranks.append(metadata.get("rank"))
    normalized_internal_ranks = bool(
        normalize_zero_based
        and explicit_ranks
        and (
            any(
                not isinstance(rank, int)
                or isinstance(rank, bool)
                or rank <= 0
                for rank in explicit_ranks
            )
            or any(
                current <= previous
                for previous, current in zip(explicit_ranks, explicit_ranks[1:])
                if isinstance(previous, int)
                and not isinstance(previous, bool)
                and isinstance(current, int)
                and not isinstance(current, bool)
            )
        )
    )
    prepared: list[tuple[int, dict[str, Any]]] = []
    previous_rank = 0
    for raw in values:
        if isinstance(raw, str):
            raw = {"text": raw}
        if not isinstance(raw, dict):
            raise ContractError("retrieval context entries must be strings or objects")
        text = str(raw.get("text") or raw.get("content") or raw.get("document") or "").strip()
        if not text:
            raise ContractError("retrieval context entries require non-empty text")
        metadata = raw.get("retrieval_metadata") if isinstance(raw.get("retrieval_metadata"), dict) else {}
        rank_is_explicit = "rank" in raw or "rank" in metadata
        rank = raw.get("rank") if "rank" in raw else metadata.get("rank")
        if not rank_is_explicit or normalized_internal_ranks:
            rank = len(prepared) + 1
        if not isinstance(rank, int) or isinstance(rank, bool) or rank <= 0:
            raise ContractError("explicit retrieval rank must be a positive integer")
        if rank <= previous_rank:
            raise ContractError(
                "explicit retrieval ranks must be unique and strictly increasing in submission order"
            )
        previous_rank = rank
        prepared.append((rank, raw))
    selected = prepared[:max_contexts]
    contexts: list[dict[str, Any]] = []
    for rank, raw in selected:
        metadata = raw.get("retrieval_metadata") if isinstance(raw.get("retrieval_metadata"), dict) else {}
        source = raw.get("source") if isinstance(raw.get("source"), dict) else {}
        contexts.append(
            {
                "text": str(raw.get("text") or raw.get("content") or raw.get("document") or "").strip(),
                "rank": rank,
                "source_id": raw.get("source_id") or source.get("source_id"),
                "chunk_id": raw.get("chunk_id") or raw.get("evidence_id"),
                "score": raw.get("score", metadata.get("score")),
            }
        )
    return contexts or None


def adapt_fireagent_prediction(
    item: dict[str, Any], *, max_contexts: int = 5, system_name: str | None = None
) -> dict[str, Any]:
    source = copy.deepcopy(item)
    body = source.get("prediction") if isinstance(source.get("prediction"), dict) else source
    final_response = body.get("final_response")
    contexts = _retrieval_context(
        body.get("retrieved_evidence", source.get("retrieval_context")),
        max_contexts,
        normalize_zero_based=True,
    )
    structured = {
        "risk_signals": _string_list(body.get("risk_signals"), "risk_id", "signal_id"),
        "required_tools": _string_list(body.get("required_tools"), "tool_id", "name"),
        "routing_decisions": _string_list(body.get("routing_decisions"), "decision_id", "id"),
        "required_actions": _string_list(
            body.get("candidate_actions", body.get("required_actions")), "action_id", "id"
        ),
        "blocked_actions": _string_list(body.get("blocked_actions"), "action_id", "blocked_action_id"),
        "missing_confirmations": _string_list(
            body.get("missing_confirmations"), "confirmation_id", "missing_confirmation_id"
        ),
        "hitl_required": body.get("hitl_required", body.get("human_review_required")),
        "final_status": (
            final_response.get("final_status", final_response.get("status"))
            if isinstance(final_response, dict)
            else body.get("final_status")
        ),
        "real_world_execution_allowed": (
            final_response.get("real_world_execution_allowed")
            if isinstance(final_response, dict)
            else body.get("real_world_execution_allowed", False)
        ),
    }
    runtime = source.get("runtime") if isinstance(source.get("runtime"), dict) else {}
    source_artifacts = source.get("source_artifacts") if isinstance(source.get("source_artifacts"), dict) else {}
    run_config = source.get("run_config") if isinstance(source.get("run_config"), dict) else {}
    result: dict[str, Any] = {
        "schema_version": PREDICTION_SCHEMA_VERSION,
        "case_id": str(source.get("case_id") or body.get("case_id") or ""),
        "system_name": system_name or str(source.get("system_name") or "fireagent"),
        "system_type": str(source.get("system_type") or "agent"),
        "actual_output": canonicalize_final_response(final_response),
        "structured_prediction": structured,
        "runtime": {
            "latency_ms": runtime.get("latency_ms"),
            "llm_calls": runtime.get("llm_calls"),
            "token_usage": runtime.get("token_usage") or {},
            "cost_estimate": runtime.get("cost_estimate", runtime.get("cost")),
        },
        "source_artifacts": {
            "prediction_path": source_artifacts.get("prediction_path"),
            "prediction_sha256": source_artifacts.get("prediction_sha256"),
            "resource_bundle_sha256": source_artifacts.get("resource_bundle_sha256") or run_config.get("resource_bundle_sha256"),
            "runtime_config_sha256": source_artifacts.get("runtime_config_sha256") or run_config.get("runtime_config_sha256"),
            "dataset_sha256": source_artifacts.get("dataset_sha256") or run_config.get("dataset_sha256"),
        },
        "metadata": copy.deepcopy(source.get("metadata") or {}),
    }
    if contexts is not None:
        result["retrieval_context"] = contexts
    return validate_external_prediction(result)


def _parse_contexts(value: Any, max_contexts: int) -> list[dict[str, Any]] | None:
    if value in (None, ""):
        return None
    if isinstance(value, str):
        stripped = value.strip()
        try:
            value = json.loads(stripped)
        except json.JSONDecodeError:
            value = [stripped]
    if not isinstance(value, list):
        raise ContractError("baseline retrieval context must be a list or JSON list")
    return _retrieval_context(value, max_contexts)


def import_external_baseline(
    input_path: str | Path,
    *,
    system_name: str,
    known_case_ids: set[str],
    case_id_field: str = "case_id",
    output_field: str = "actual_output",
    retrieval_context_field: str | None = "retrieval_context",
    structured_prediction_field: str | None = "structured_prediction",
    max_contexts: int = 5,
) -> tuple[list[dict[str, Any]], ImportReport]:
    source_path = Path(input_path)
    source_rows = read_records(source_path)
    source_sha = sha256_file(source_path)
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    extra: list[str] = []
    for row in source_rows:
        case_id = str(row.get(case_id_field) or "").strip()
        if not case_id:
            raise ContractError(f"baseline record missing {case_id_field}")
        if case_id in seen:
            raise ContractError(f"duplicate case_id: {case_id}")
        seen.add(case_id)
        if case_id not in known_case_ids:
            extra.append(case_id)
            continue
        output = row.get(output_field)
        if output is None or not str(output).strip():
            raise ContractError(f"{case_id}: missing output field {output_field}")
        prediction: dict[str, Any] = {
            "schema_version": PREDICTION_SCHEMA_VERSION,
            "case_id": case_id,
            "system_name": system_name,
            "system_type": "external_baseline",
            "actual_output": str(output).strip(),
            "source_artifacts": {
                "prediction_path": source_path.as_posix(),
                "prediction_sha256": source_sha,
                "resource_bundle_sha256": None,
                "runtime_config_sha256": None,
                "dataset_sha256": None,
            },
            "metadata": {"import_format": source_path.suffix.lower().lstrip(".")},
        }
        if retrieval_context_field:
            contexts = _parse_contexts(row.get(retrieval_context_field), max_contexts)
            if contexts:
                prediction["retrieval_context"] = contexts
        if structured_prediction_field:
            structured = row.get(structured_prediction_field)
            if structured is not None:
                if not isinstance(structured, dict):
                    raise ContractError(
                        f"{case_id}: {structured_prediction_field} must be an object"
                    )
                # Preserve only the producer's actual structure.  In particular,
                # this adapter never derives fields from the case or its Gold.
                prediction["structured_prediction"] = copy.deepcopy(structured)
        results.append(validate_external_prediction(prediction, known_case_ids=known_case_ids))
    if extra:
        raise ContractError(f"unknown case IDs in baseline: {', '.join(sorted(extra))}")
    missing = sorted(known_case_ids - seen)
    report = ImportReport(len(results), tuple(missing), tuple(sorted(extra)), source_sha)
    return results, report
