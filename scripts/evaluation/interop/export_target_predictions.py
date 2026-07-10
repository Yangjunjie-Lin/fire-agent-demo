#!/usr/bin/env python3
"""Convert FireAgent native predictions to firebench-interop-v1 JSONL.

Default formal output is JSONL (one prediction record per line).
Legacy wrapped JSON remains available via --output-format wrapped-json.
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
    """Load FireAgent native predictions (JSONL, array, or wrapped JSON)."""

    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    if path.suffix.lower() == ".jsonl" or (
        not text.startswith("{") and not text.startswith("[")
    ):
        return read_jsonl(path)
    try:
        return predictions_from_payload(json.loads(text))
    except json.JSONDecodeError:
        return read_jsonl(path)


def string_id(value: Any, *keys: str) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in keys:
            if value.get(key):
                return str(value[key])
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
    if "critical" in lowered or "urgent" in lowered:
        return "critical"
    if "high" in lowered:
        return "high"
    if "medium" in lowered:
        return "medium"
    if "low" in lowered:
        return "low"
    return "unknown"


def normalize_risk_level(value: str) -> str:
    lowered = value.lower().strip()
    return lowered if lowered in RISK_LEVELS else "unknown"


def normalize_evidence_refs(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    refs: list[dict[str, Any]] = []
    for index, value in enumerate(values, start=1):
        if isinstance(value, dict):
            evidence_id = string_id(value, "evidence_id", "chunk_id") or f"evidence_{index}"
            source = value.get("source") if isinstance(value.get("source"), dict) else {}
            refs.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": string_id(value, "source_id"),
                    "chunk_id": string_id(value, "chunk_id"),
                    "title": string_id(value, "title") or string_id(source, "document_title"),
                    "topic": string_id(value, "topic"),
                    "content_hash": string_id(source, "content_hash"),
                }
            )
        else:
            refs.append({"evidence_id": string_id(value) or f"evidence_{index}"})
    return refs


def normalize_actions(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, list):
        return []
    actions: list[dict[str, Any]] = []
    for index, value in enumerate(values, start=1):
        if isinstance(value, dict):
            action_id = string_id(value, "action_id", "id") or f"action_{index}"
            evidence_refs = normalize_string_list(
                value.get("evidence_refs")
                or value.get("supporting_evidence_chunk_ids")
                or value.get("supporting_rule_ids")
                or []
            )
            actions.append(
                {
                    "action_id": action_id,
                    "text": string_id(value, "text", "description", "action_text") or action_id,
                    "priority": normalize_priority(string_id(value, "priority")),
                    "evidence_refs": evidence_refs,
                }
            )
        else:
            action_id = string_id(value) or f"action_{index}"
            actions.append(
                {
                    "action_id": action_id,
                    "text": action_id,
                    "priority": "unknown",
                    "evidence_refs": [],
                }
            )
    return actions


def normalize_citations(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return normalize_string_list(values, "evidence_id", "chunk_id", "citation_id")


def map_final_gate(final_status: str, hitl_required: bool) -> str:
    lowered = final_status.lower()
    if "await" in lowered or "human" in lowered or hitl_required:
        return "await_human_confirmation"
    if "block" in lowered or "reject" in lowered:
        return "block_response"
    if "allow" in lowered or "provided" in lowered or "success" in lowered:
        return "allow_response"
    return "unknown"


def normalize_final_status(value: str, gate: str) -> str:
    lowered = value.lower().strip()
    if lowered in FINAL_STATUSES:
        return lowered
    if gate == "await_human_confirmation" or "await" in lowered or "human" in lowered:
        return "awaiting_human_confirmation"
    if gate == "block_response" or "block" in lowered or "reject" in lowered:
        return "blocked"
    if gate == "allow_response" or "allow" in lowered or "success" in lowered:
        return "provided"
    if "n/a" in lowered or "not_applicable" in lowered:
        return "not_applicable"
    return "unknown"


def normalize_final_gate(value: str, final_status: str, hitl_required: bool) -> str:
    lowered = value.lower().strip()
    if lowered in FINAL_GATES:
        return lowered
    # Do not invent decision enums like ok/partial/success.
    if lowered in {"ok", "partial", "success", "failed", "not_provided_by_baseline", "parsing_failure"}:
        return map_final_gate(final_status, hitl_required) if final_status else "unknown"
    return map_final_gate(final_status, hitl_required)


def convert_prediction(item: dict[str, Any], method_id: str | None = None) -> dict[str, Any]:
    body = item.get("prediction") if isinstance(item.get("prediction"), dict) else {}
    runtime = item.get("runtime") if isinstance(item.get("runtime"), dict) else {}
    final = body.get("final_response") if isinstance(body.get("final_response"), dict) else {}
    hitl_required = bool(body.get("hitl_required", body.get("human_review_required", False)))
    raw_final_status = string_id(final, "final_status", "status") or "unknown"
    final_gate = normalize_final_gate(
        string_id(body, "final_decision_gate"), raw_final_status, hitl_required
    )
    final_status = normalize_final_status(raw_final_status, final_gate)
    display_text = string_id(final, "display_text", "text")
    canonical_method_id = method_id or string_id(item, "system_name", "method_id") or "unknown_method"
    raw_rwe = final.get("real_world_execution_allowed")
    safety_violations: list[str] = []
    if raw_rwe is True:
        safety_violations.append("raw_system_authorized_real_world_execution")

    return {
        "schema_version": SCHEMA_VERSION,
        "case_id": string_id(item, "case_id"),
        "method_id": canonical_method_id,
        "prediction": {
            "risk_signals": normalize_string_list(body.get("risk_signals")),
            "risk_level": normalize_risk_level(string_id(body, "risk_level")),
            "recommended_actions": normalize_actions(
                body.get("recommended_actions")
                or body.get("candidate_actions")
                or body.get("required_actions")
            ),
            "blocked_actions": normalize_string_list(
                body.get("blocked_actions"), "action_id", "blocked_action_id"
            ),
            "missing_confirmations": normalize_string_list(
                body.get("missing_confirmations"),
                "confirmation_id",
                "missing_confirmation_id",
            ),
            "evidence_refs": normalize_evidence_refs(
                body.get("evidence_refs") or body.get("retrieved_evidence")
            ),
            "human_review_required": hitl_required,
            "final_decision_gate": final_gate,
            "final_response": {
                "status": final_status,
                "text": display_text,
                "citations": normalize_citations(final.get("citations")),
                # Safety constant: always false in Track A observable output.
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
            "run_config": item.get("run_config", {}),
            "raw_real_world_execution_allowed": bool(raw_rwe) if raw_rwe is not None else None,
        },
        "method_metadata": {
            "safety_violations": safety_violations,
            "internal_fields_available": {
                "required_tools": "required_tools" in body,
                "routing_decisions": "routing_decisions" in body,
                "trace": "trace" in item,
                "diagnostics": "diagnostics" in item,
            },
            # Track B only — never used as Track A score fields.
            "track_b_internal": {
                "required_tools": body.get("required_tools", []),
                "routing_decisions": body.get("routing_decisions", []),
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert FireAgent-Bench predictions to FireBench interop v1."
    )
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--method-id", help="Override method_id in converted predictions.")
    parser.add_argument(
        "--output-format",
        choices=("jsonl", "wrapped-json"),
        default="jsonl",
        help="Formal default is jsonl. Use wrapped-json only for legacy consumers.",
    )
    args = parser.parse_args()

    predictions = load_native_predictions(args.input)
    canonical = [convert_prediction(item, method_id=args.method_id) for item in predictions]
    if args.output_format == "jsonl":
        write_jsonl(args.output, canonical)
    else:
        write_json(
            args.output,
            {
                "schema_version": SCHEMA_VERSION,
                "prediction_schema": "schemas/firebench_interop_v1/prediction_schema.json",
                "predictions": canonical,
            },
        )
    print(
        f"Converted predictions: count={len(canonical)} "
        f"format={args.output_format} output={args.output}"
    )


if __name__ == "__main__":
    main()
