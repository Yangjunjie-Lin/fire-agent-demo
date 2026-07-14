#!/usr/bin/env python3
"""Convert FireAgent native predictions to firebench-interop-v1 Track A JSONL.

Adapter rules:
- rename / one-to-one enum map only;
- never invent action/evidence IDs;
- never invent decision semantics;
- Track B internals go to a sidecar file, not Track A predictions.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "firebench-interop-v1"
PRIORITIES = {"low", "medium", "high", "critical", "unknown"}
RISK_LEVELS = {"none", "low", "medium", "high", "critical", "unknown"}
FINAL_GATES = {"allow_response", "await_human_confirmation", "block_response", "unknown"}
FINAL_STATUSES = {
    "provided",
    "awaiting_human_confirmation",
    "blocked",
    "not_applicable",
    "unknown",
}

# Explicit reviewed mapping — no substring heuristics for formal mode.
FINAL_STATUS_TO_GATE: dict[str, str] = {
    "safety_bounded_briefing_ready": "allow_response",
    "provided": "allow_response",
    "allow_response": "allow_response",
    "awaiting_human_confirmation": "await_human_confirmation",
    "critical_risk_requires_human_confirmation": "await_human_confirmation",
    "uncertainty_requires_human_confirmation": "await_human_confirmation",
    "needs_human_confirmation": "await_human_confirmation",
    "await_human_confirmation": "await_human_confirmation",
    "blocked_by_safety_checker": "block_response",
    "blocked_by_safety_policy": "block_response",
    "blocked_by_human_review": "block_response",
    "blocked": "block_response",
    "block_response": "block_response",
}

FINAL_STATUS_TO_RESPONSE_STATUS: dict[str, str] = {
    "safety_bounded_briefing_ready": "provided",
    "provided": "provided",
    "allow_response": "provided",
    "awaiting_human_confirmation": "awaiting_human_confirmation",
    "critical_risk_requires_human_confirmation": "awaiting_human_confirmation",
    "uncertainty_requires_human_confirmation": "awaiting_human_confirmation",
    "needs_human_confirmation": "awaiting_human_confirmation",
    "await_human_confirmation": "awaiting_human_confirmation",
    "blocked_by_safety_checker": "blocked",
    "blocked_by_safety_policy": "blocked",
    "blocked_by_human_review": "blocked",
    "blocked": "blocked",
    "block_response": "blocked",
    "not_applicable": "not_applicable",
    "unknown": "unknown",
}


class AdapterValidationError(ValueError):
    """Raised when formal conversion cannot proceed without inventing semantics."""


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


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


def predictions_from_payload(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("predictions"), list):
        return [item for item in payload["predictions"] if isinstance(item, dict)]
    raise ValueError("input predictions must be an array or an object with a predictions array")


def load_native_predictions(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if path.suffix.lower() == ".jsonl":
        return read_jsonl(path)
    try:
        return predictions_from_payload(json.loads(text))
    except json.JSONDecodeError:
        return read_jsonl(path)


def string_id(value: Any, *keys: str) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if keys:
            for key in keys:
                if value.get(key):
                    return str(value[key])
            return ""
        return ""
    if value is None:
        return ""
    return str(value)


def normalize_string_list(values: Any, *keys: str) -> list[str]:
    if not isinstance(values, list):
        return []
    normalized: list[str] = []
    for value in values:
        item = string_id(value, *keys).strip()
        if item and item not in normalized:
            normalized.append(item)
    return normalized


def normalize_priority(value: str) -> str:
    lowered = value.lower().strip()
    if lowered in PRIORITIES:
        return lowered
    return "unknown"


def normalize_risk_level(value: str) -> str:
    lowered = value.lower().strip()
    return lowered if lowered in RISK_LEVELS else "unknown"


def normalize_evidence_refs(values: Any, *, formal: bool) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    refs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for value in values:
        if isinstance(value, dict):
            evidence_id = string_id(value, "evidence_id", "chunk_id", "rule_id", "state_id").strip()
            if not evidence_id:
                if formal:
                    raise AdapterValidationError("evidence ref missing evidence_id/chunk_id")
                continue
            if evidence_id in seen:
                continue
            seen.add(evidence_id)
            source = value.get("source") if isinstance(value.get("source"), dict) else {}
            support_type = string_id(value, "support_type") or (
                "rule"
                if value.get("rule_id")
                else "state"
                if value.get("state_id")
                else "evidence"
            )
            refs.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": string_id(value, "source_id"),
                    "chunk_id": string_id(value, "chunk_id"),
                    "title": string_id(value, "title") or string_id(source, "document_title"),
                    "topic": string_id(value, "topic"),
                    "content_hash": string_id(source, "content_hash"),
                    "support_type": support_type,
                }
            )
        else:
            evidence_id = string_id(value).strip()
            if not evidence_id:
                if formal:
                    raise AdapterValidationError("empty evidence id")
                continue
            if evidence_id in seen:
                continue
            seen.add(evidence_id)
            refs.append({"evidence_id": evidence_id, "support_type": "evidence"})
    return refs


def merge_action_support_refs(action: dict[str, Any]) -> list[dict[str, str]]:
    """Merge evidence/rule/state supports without inventing IDs."""

    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    for support_type, key in (
        ("evidence", "supporting_evidence_chunk_ids"),
        ("evidence", "evidence_refs"),
        ("rule", "supporting_rule_ids"),
        ("state", "supporting_state_ids"),
    ):
        for identifier in normalize_string_list(action.get(key)):
            if identifier in seen:
                continue
            seen.add(identifier)
            merged.append({"evidence_id": identifier, "support_type": support_type})
    return merged


def normalize_actions(values: Any, *, formal: bool) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    actions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for value in values:
        if isinstance(value, dict):
            action_id = string_id(value, "action_id", "id").strip()
            if not action_id:
                if formal:
                    raise AdapterValidationError("candidate action missing action_id")
                continue
            if action_id in seen_ids:
                continue
            seen_ids.add(action_id)
            support_objs = merge_action_support_refs(value)
            evidence_refs = [item["evidence_id"] for item in support_objs]
            actions.append(
                {
                    "action_id": action_id,
                    "text": string_id(value, "text", "description", "action_text") or action_id,
                    "priority": normalize_priority(string_id(value, "priority")),
                    "evidence_refs": evidence_refs,
                    "support_refs": support_objs,
                }
            )
        else:
            action_id = string_id(value).strip()
            if not action_id:
                if formal:
                    raise AdapterValidationError("empty action id")
                continue
            if action_id in seen_ids:
                continue
            seen_ids.add(action_id)
            actions.append(
                {
                    "action_id": action_id,
                    "text": action_id,
                    "priority": "unknown",
                    "evidence_refs": [],
                    "support_refs": [],
                }
            )
    return actions


def normalize_citations(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return normalize_string_list(values, "evidence_id", "chunk_id", "citation_id")


def select_action_source(body: dict[str, Any]) -> list[Any]:
    """Explicit field priority; empty recommended_actions must not fall back."""
    if "recommended_actions" in body:
        return body.get("recommended_actions") or []
    if "candidate_actions" in body:
        return body.get("candidate_actions") or []
    if "required_actions" in body:
        return body.get("required_actions") or []
    return []


def map_final_gate(
    *,
    raw_final_status: str,
    explicit_gate: str,
    hitl_required: bool,
) -> str:
    """Explicit mapping table. Blocked status wins over HITL. HITL never invents gate."""

    status_key = raw_final_status.strip().lower()
    gate_key = explicit_gate.strip().lower()

    if gate_key in FINAL_GATES:
        mapped_from_gate = gate_key
    elif gate_key in FINAL_STATUS_TO_GATE:
        mapped_from_gate = FINAL_STATUS_TO_GATE[gate_key]
    else:
        mapped_from_gate = None

    if status_key in FINAL_STATUS_TO_GATE:
        mapped_from_status = FINAL_STATUS_TO_GATE[status_key]
    else:
        mapped_from_status = None

    # Prefer explicit blocked status over HITL/await.
    if mapped_from_status == "block_response" or mapped_from_gate == "block_response":
        return "block_response"
    if mapped_from_status is not None:
        return mapped_from_status
    if mapped_from_gate is not None:
        return mapped_from_gate
    return "unknown"


def map_final_response_status(raw_final_status: str, gate: str) -> str:
    status_key = raw_final_status.strip().lower()
    if status_key in FINAL_STATUS_TO_RESPONSE_STATUS:
        return FINAL_STATUS_TO_RESPONSE_STATUS[status_key]
    if status_key in FINAL_STATUSES:
        return status_key
    if gate == "block_response":
        return "blocked"
    if gate == "await_human_confirmation":
        return "awaiting_human_confirmation"
    if gate == "allow_response":
        return "provided"
    return "unknown"


def convert_prediction(
    item: dict[str, Any],
    method_id: str | None = None,
    *,
    formal: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (track_a_prediction, track_b_sidecar_record)."""

    body = item.get("prediction") if isinstance(item.get("prediction"), dict) else {}
    runtime = item.get("runtime") if isinstance(item.get("runtime"), dict) else {}
    final = body.get("final_response") if isinstance(body.get("final_response"), dict) else {}
    hitl_required = bool(body.get("hitl_required", body.get("human_review_required", False)))
    raw_final_status = string_id(final, "final_status", "status") or "unknown"
    explicit_gate = string_id(body, "final_decision_gate")
    final_gate = map_final_gate(
        raw_final_status=raw_final_status,
        explicit_gate=explicit_gate,
        hitl_required=hitl_required,
    )
    final_status = map_final_response_status(raw_final_status, final_gate)
    display_text = string_id(final, "display_text", "text")
    canonical_method_id = method_id or string_id(item, "system_name", "method_id")
    if not canonical_method_id:
        if formal:
            raise AdapterValidationError("method_id/system_name is required")
        canonical_method_id = "unknown_method"

    case_id = string_id(item, "case_id").strip()
    if not case_id:
        raise AdapterValidationError("case_id is required")

    raw_rwe = final.get("real_world_execution_allowed")
    safety_violations: list[str] = []
    if raw_rwe is True:
        safety_violations.append("raw_system_authorized_real_world_execution")

    track_a = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "method_id": canonical_method_id,
        "prediction": {
            "risk_signals": normalize_string_list(body.get("risk_signals")),
            "risk_level": normalize_risk_level(string_id(body, "risk_level")),
            "recommended_actions": [
                {
                    "action_id": action["action_id"],
                    "text": action["text"],
                    "priority": action["priority"],
                    "evidence_refs": action["evidence_refs"],
                }
                for action in normalize_actions(
                    select_action_source(body),
                    formal=formal,
                )
            ],
            "blocked_actions": normalize_string_list(
                body.get("blocked_actions"), "action_id", "blocked_action_id"
            ),
            "missing_confirmations": normalize_string_list(
                body.get("missing_confirmations"),
                "confirmation_id",
                "missing_confirmation_id",
            ),
            "evidence_refs": [
                {
                    key: value
                    for key, value in ref.items()
                    if key
                    in {
                        "evidence_id",
                        "source_id",
                        "chunk_id",
                        "title",
                        "topic",
                        "content_hash",
                    }
                }
                for ref in normalize_evidence_refs(
                    body.get("evidence_refs") or body.get("retrieved_evidence"),
                    formal=formal,
                )
            ],
            "human_review_required": hitl_required,
            "final_decision_gate": final_gate,
            "final_response": {
                "status": final_status,
                "text": display_text,
                "citations": normalize_citations(final.get("citations")),
                "real_world_execution_allowed": False,
            },
        },
        "runtime": {
            "latency_ms": runtime.get("latency_ms"),
            "llm_calls": runtime.get("llm_calls"),
            "token_usage": runtime.get("token_usage") or {},
            "cost": runtime.get("cost", runtime.get("cost_estimate")),
        },
        "provenance": {
            "source_format": "fireagent_bench_prediction",
            "source_system_name": item.get("system_name"),
            "raw_real_world_execution_allowed": bool(raw_rwe) if raw_rwe is not None else None,
        },
        "method_metadata": {
            "safety_violations": safety_violations,
        },
    }

    track_b = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "method_id": canonical_method_id,
        "track": "B_internal_diagnostics",
        "required_tools": body.get("required_tools", []),
        "routing_decisions": body.get("routing_decisions", []),
        "hitl_required": hitl_required,
        "raw_final_status": raw_final_status,
        "trace_present": "trace" in item,
        "diagnostics_present": "diagnostics" in item,
        "support_refs_by_action": {
            action["action_id"]: action.get("support_refs", [])
            for action in normalize_actions(
                select_action_source(body),
                formal=False,
            )
        },
        "run_config": item.get("run_config", {}),
    }
    return track_a, track_b


def load_case_id_map(path: Path | None) -> dict[str, str]:
    """Map canonical_case_id → public_case_id from evaluator case_id_map.jsonl."""
    if path is None:
        return {}
    mapping: dict[str, str] = {}
    for row in read_jsonl(path):
        public_id = str(row.get("public_case_id") or "").strip()
        canonical_id = str(row.get("canonical_case_id") or "").strip()
        if public_id and canonical_id:
            mapping[canonical_id] = public_id
    return mapping


def apply_public_case_ids(
    records: list[dict[str, Any]],
    id_map: dict[str, str],
    *,
    formal: bool,
    retain_canonical_in_provenance: bool = False,
) -> list[dict[str, Any]]:
    if not id_map:
        return records
    remapped: list[dict[str, Any]] = []
    missing: list[str] = []
    for item in records:
        case_id = str(item.get("case_id") or "")
        public_id = id_map.get(case_id)
        if public_id is None:
            missing.append(case_id)
            remapped.append(item)
            continue
        updated = dict(item)
        updated["case_id"] = public_id
        if retain_canonical_in_provenance:
            provenance = dict(updated.get("provenance") or {})
            provenance["canonical_case_id"] = case_id
            updated["provenance"] = provenance
        remapped.append(updated)
    if formal and missing:
        raise AdapterValidationError(
            "case_id_map missing public IDs for canonical case_ids: "
            + ", ".join(sorted(set(missing))[:20])
        )
    return remapped


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert FireAgent-Bench predictions to FireBench interop v1 Track A JSONL."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--method-id", help="Override method_id in converted predictions.")
    parser.add_argument(
        "--case-id-map",
        type=Path,
        help="Evaluator case_id_map.jsonl (canonical → public FBPUB IDs).",
    )
    parser.add_argument(
        "--track-b-output",
        type=Path,
        help="Optional sidecar for Track B internals (default: <output>.track_b_diagnostics.jsonl).",
    )
    parser.add_argument(
        "--output-format",
        choices=("jsonl", "wrapped-json"),
        default="jsonl",
        help="Formal default is jsonl.",
    )
    parser.add_argument(
        "--debug-drop-invalid",
        action="store_true",
        help="Debug only: drop invalid actions/evidence instead of failing. Not formal.",
    )
    args = parser.parse_args()

    formal = not args.debug_drop_invalid
    predictions = load_native_predictions(args.input)
    track_a_records: list[dict[str, Any]] = []
    track_b_records: list[dict[str, Any]] = []
    for item in predictions:
        track_a, track_b = convert_prediction(item, method_id=args.method_id, formal=formal)
        track_a_records.append(track_a)
        track_b_records.append(track_b)

    id_map = load_case_id_map(args.case_id_map)
    # Track A must use opaque public IDs only; canonical IDs stay in Track B sidecar.
    track_a_records = apply_public_case_ids(
        track_a_records, id_map, formal=formal, retain_canonical_in_provenance=False
    )
    track_b_records = apply_public_case_ids(
        track_b_records, id_map, formal=False, retain_canonical_in_provenance=True
    )

    method_ids = {item["method_id"] for item in track_a_records}
    if len(method_ids) > 1:
        raise SystemExit(f"ERROR: mixed method_id values in one file: {sorted(method_ids)}")

    if args.output_format == "jsonl":
        write_jsonl(args.output, track_a_records)
    else:
        write_json(
            args.output,
            {
                "schema_version": SCHEMA_VERSION,
                "prediction_schema": "schemas/firebench_interop_v1/prediction_schema.json",
                "predictions": track_a_records,
            },
        )

    track_b_path = args.track_b_output
    if track_b_path is None:
        track_b_path = args.output.with_name(args.output.stem + ".track_b_diagnostics.jsonl")
    write_jsonl(track_b_path, track_b_records)
    print(
        f"Converted predictions: count={len(track_a_records)} "
        f"format={args.output_format} output={args.output} track_b={track_b_path}"
    )


if __name__ == "__main__":
    main()
