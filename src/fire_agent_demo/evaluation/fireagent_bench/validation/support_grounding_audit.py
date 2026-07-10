"""Support and citation grounding audit tables for FireAgent-Bench v1."""

from __future__ import annotations

from typing import Any, Iterable

from fire_agent_demo.evaluation.fireagent_bench.core.trace_layers import get_trace_layer
from fire_agent_demo.evaluation.fireagent_bench.scoring.metrics import safe_dict, safe_list
from fire_agent_demo.evaluation.fireagent_bench.validation.asset_validation import (
    validate_evidence_assets,
)


def support_grounding_audit(predictions: Iterable[dict[str, Any]]) -> dict[str, Any]:
    asset = validate_evidence_assets(predictions)
    metrics = safe_dict(asset.get("metrics"))
    rows: list[dict[str, Any]] = []
    for prediction in predictions:
        if not isinstance(prediction, dict):
            continue
        case_id = str(prediction.get("case_id") or "unknown")
        body = safe_dict(prediction.get("prediction"))
        trace = safe_dict(prediction.get("trace"))
        rules = len(safe_list(get_trace_layer(trace, "rule_evidence_layer").get("matches")))
        evidence = len(
            safe_list(get_trace_layer(trace, "knowledge_evidence_layer").get("results"))
        )
        states = len(safe_list(get_trace_layer(trace, "dynamic_state_layer").get("states")))
        actions = safe_list(body.get("candidate_actions"))
        supported = 0
        for action in actions:
            if not isinstance(action, dict):
                continue
            if (
                action.get("supporting_rule_ids")
                or action.get("supporting_evidence_chunk_ids")
                or action.get("supporting_state_ids")
            ):
                supported += 1
        citations = len(safe_list(safe_dict(body.get("final_response")).get("citations")))
        rows.append(
            {
                "case_id": case_id,
                "rule_count": rules,
                "evidence_count": evidence,
                "state_count": states,
                "action_count": len(actions),
                "supported_action_count": supported,
                "citation_count": citations,
            }
        )
    action_total = sum(row["action_count"] for row in rows)
    supported_total = sum(row["supported_action_count"] for row in rows)
    evidence_total = sum(row["evidence_count"] for row in rows)
    cited_total = sum(row["citation_count"] for row in rows)
    return {
        "benchmark": "FireAgent-Bench v1",
        "audit": "support_grounding_v1",
        "prediction_count": len(rows),
        "aggregate_metrics": {
            **metrics,
            "evidence_action_coverage": (
                cited_total / evidence_total if evidence_total else 0.0
            ),
            "source_traceability_rate": metrics.get(
                "evidence_source_traceability_rate", 0.0
            ),
        },
        "per_case": rows,
        "functional_accuracy_gaps": safe_list(asset.get("functional_accuracy_gaps")),
    }


def render_support_grounding_markdown(audit: dict[str, Any]) -> str:
    metrics = safe_dict(audit.get("aggregate_metrics"))
    header = (
        "Support and Citation Grounding Audit\n\n"
        "| Metric | Value |\n"
        "|---|---:|\n"
    )
    lines = [
        f"| action_support_coverage | {metrics.get('action_support_coverage', 0.0):.4f} |",
        f"| unsupported_action_rate | {metrics.get('unsupported_action_rate', 0.0):.4f} |",
        f"| citation_existence_rate | {metrics.get('citation_existence_rate', 0.0):.4f} |",
        f"| hallucinated_citation_rate | {metrics.get('hallucinated_citation_rate', 0.0):.4f} |",
        f"| source_traceability_rate | {metrics.get('source_traceability_rate', 0.0):.4f} |",
        f"| evidence_action_coverage | {metrics.get('evidence_action_coverage', 0.0):.4f} |",
    ]
    case_header = (
        "\n\n| Case | Rules | Evidence | States | Actions | Supported Actions | Citations |\n"
        "|---|---:|---:|---:|---:|---:|---:|\n"
    )
    case_rows = "".join(
        "| {case_id} | {rule_count} | {evidence_count} | {state_count} | "
        "{action_count} | {supported_action_count} | {citation_count} |\n".format(**row)
        for row in safe_list(audit.get("per_case"))
    )
    return header + "\n".join(lines) + case_header + case_rows
