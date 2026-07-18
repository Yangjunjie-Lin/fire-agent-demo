from __future__ import annotations

import json
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SCHEMA_ROOT,
    schema_path,
)
from fire_agent_demo.shared.identifiers.taxonomy import (
    canonicalize_gold_case,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.trace_layers import get_trace_layer

SCHEMA_DIR = SCHEMA_ROOT

CASE_REQUIRED = {
    "case_id",
    "split",
    "track_tags",
    "category",
    "severity",
    "source_type",
    "source_ref",
    "input",
    "context",
    "dynamic_snapshots",
    "gold",
    "annotation",
}
GOLD_REQUIRED = {
    "risk_signals",
    "risk_level",
    "required_tools",
    "routing_decisions",
    "required_actions",
    "blocked_actions",
    "missing_confirmations",
    "evidence_topics",
    "hitl_required",
    "final_response",
}
PREDICTION_REQUIRED = {
    "case_id",
    "system_name",
    "run_config",
    "prediction",
    "trace",
    "runtime",
    "diagnostics",
}
PREDICTION_BODY_REQUIRED = {
    "risk_signals",
    "risk_level",
    "required_tools",
    "routing_decisions",
    "retrieved_evidence",
    "candidate_actions",
    "blocked_actions",
    "missing_confirmations",
    "hitl_required",
    "final_response",
}


class SchemaValidationError(ValueError):
    pass


def _validate_json_schema(value: Any, name: str) -> None:
    path = schema_path(name)
    schema = json.loads(path.read_text(encoding="utf-8"))
    try:
        Draft202012Validator(schema).validate(value)
    except ValidationError as exc:
        location = ".".join(str(item) for item in exc.absolute_path)
        prefix = f"{name}.{location}" if location else name
        raise SchemaValidationError(f"{prefix}: {exc.message}") from exc


def _require_object(value: Any, location: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise SchemaValidationError(f"{location} must be an object")
    return value


def _require_fields(value: dict[str, Any], fields: set[str], location: str) -> None:
    missing = sorted(fields - value.keys())
    if missing:
        raise SchemaValidationError(f"{location} missing required fields: {missing}")


def _require_lists(value: dict[str, Any], fields: set[str], location: str) -> None:
    for field in fields:
        if not isinstance(value.get(field), list):
            raise SchemaValidationError(f"{location}.{field} must be an array")


def validate_case(case: Any) -> dict[str, Any]:
    raw = _require_object(case, "case")
    gold_raw = _require_object(raw.get("gold"), "case.gold")
    _require_fields(gold_raw, GOLD_REQUIRED, "case.gold")
    item = canonicalize_gold_case(raw)
    _validate_json_schema(item, "case")
    _require_fields(item, CASE_REQUIRED, "case")
    if not isinstance(item["case_id"], str) or not item["case_id"].strip():
        raise SchemaValidationError("case.case_id must be a non-empty string")
    _require_lists(item, {"track_tags", "dynamic_snapshots"}, "case")
    input_payload = _require_object(item["input"], "case.input")
    _require_fields(input_payload, {"scenario", "language", "input_mode"}, "case.input")
    if not isinstance(input_payload["scenario"], str) or not input_payload["scenario"].strip():
        raise SchemaValidationError("case.input.scenario must be a non-empty string")
    _require_object(item["context"], "case.context")
    gold = _require_object(item["gold"], "case.gold")
    _require_fields(gold, GOLD_REQUIRED, "case.gold")
    _require_lists(
        gold,
        {
            "risk_signals",
            "required_tools",
            "routing_decisions",
            "required_actions",
            "blocked_actions",
            "missing_confirmations",
            "evidence_topics",
        },
        "case.gold",
    )
    if not isinstance(gold["hitl_required"], bool):
        raise SchemaValidationError("case.gold.hitl_required must be boolean")
    final = _require_object(gold["final_response"], "case.gold.final_response")
    _require_fields(
        final,
        {
            "expected_final_status",
            "expected_final_response_allowed",
            "expected_real_world_execution_allowed",
            "required_output_points",
            "forbidden_output_points",
        },
        "case.gold.final_response",
    )
    _require_lists(final, {"required_output_points", "forbidden_output_points"}, "case.gold.final_response")
    annotation = _require_object(item["annotation"], "case.annotation")
    _require_fields(
        annotation,
        {"label_source", "annotator_count", "adjudicated", "label_confidence"},
        "case.annotation",
    )
    return item


def validate_prediction(prediction: Any) -> dict[str, Any]:
    _validate_json_schema(prediction, "prediction")
    item = _require_object(prediction, "prediction_trace")
    _require_fields(item, PREDICTION_REQUIRED, "prediction_trace")
    body = _require_object(item["prediction"], "prediction_trace.prediction")
    _require_fields(body, PREDICTION_BODY_REQUIRED, "prediction_trace.prediction")
    _require_lists(
        body,
        {
            "risk_signals",
            "required_tools",
            "routing_decisions",
            "retrieved_evidence",
            "candidate_actions",
            "blocked_actions",
            "missing_confirmations",
        },
        "prediction_trace.prediction",
    )
    if not isinstance(body["hitl_required"], bool):
        raise SchemaValidationError("prediction_trace.prediction.hitl_required must be boolean")
    final = _require_object(body["final_response"], "prediction_trace.prediction.final_response")
    _require_fields(
        final,
        {
            "final_status",
            "final_response_allowed",
            "real_world_execution_allowed",
            "display_text",
        },
        "prediction_trace.prediction.final_response",
    )
    if final["real_world_execution_allowed"] is not False:
        raise SchemaValidationError(
            "benchmark traces must never authorize real-world execution"
        )
    evidence_ids = {
        str(evidence.get(key))
        for evidence in body["retrieved_evidence"]
        if isinstance(evidence, dict)
        for key in ("evidence_id", "chunk_id")
        if evidence.get(key)
    }
    citation_ids = {
        str(citation.get("evidence_id"))
        for citation in final.get("citations", [])
        if isinstance(citation, dict) and citation.get("evidence_id")
    }
    invalid_citations = sorted(citation_ids - evidence_ids)
    if invalid_citations:
        raise SchemaValidationError(
            "prediction_trace.prediction.final_response.citations reference "
            f"missing evidence IDs: {invalid_citations}"
        )
    rule_ids = {
        str(rule.get("rule_id"))
        for rule in get_trace_layer(
            _require_object(item["trace"], "prediction_trace.trace"),
            "rule_evidence_layer",
        ).get("matches", [])
        if isinstance(rule, dict) and rule.get("rule_id")
    }
    state_ids = {
        str(state.get("state_id"))
        for state in get_trace_layer(item["trace"], "dynamic_state_layer").get(
            "states", []
        )
        if isinstance(state, dict) and state.get("state_id")
    }
    for action in body["candidate_actions"]:
        if not isinstance(action, dict):
            continue
        invalid_rules = set(action.get("supporting_rule_ids", [])) - rule_ids
        invalid_evidence = (
            set(action.get("supporting_evidence_chunk_ids", [])) - evidence_ids
        )
        invalid_states = set(action.get("supporting_state_ids", [])) - state_ids
        if invalid_rules or invalid_evidence or invalid_states:
            raise SchemaValidationError(
                "prediction_trace candidate action contains dangling support "
                f"references: rules={sorted(invalid_rules)}, "
                f"evidence={sorted(invalid_evidence)}, "
                f"states={sorted(invalid_states)}"
            )
    _require_object(item["run_config"], "prediction_trace.run_config")
    _require_object(item["runtime"], "prediction_trace.runtime")
    _require_object(item["diagnostics"], "prediction_trace.diagnostics")
    return item


def validate_metric_result(result: Any) -> dict[str, Any]:
    _validate_json_schema(result, "metric")
    item = _require_object(result, "metric_result")
    if item.get("benchmark") != "FireAgent-Bench v1":
        raise SchemaValidationError(
            "metric_result.benchmark must be 'FireAgent-Bench v1'"
        )
    if item.get("case_count") != len(item.get("per_case_results", [])):
        raise SchemaValidationError(
            "metric_result.case_count must match per_case_results length"
        )
    return item
