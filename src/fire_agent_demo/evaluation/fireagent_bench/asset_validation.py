"""Structural validation metrics for normalized evidence-layer benchmark assets."""

from __future__ import annotations

from typing import Any, Iterable

from .metrics import safe_dict, safe_list
from .trace_layers import get_trace_layer, iter_trace_layers
from .taxonomy import canonical_id


def _rate(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator else 1.0


def _valid_id(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _taxonomy_values(prediction: dict[str, Any]) -> list[tuple[str, str]]:
    body = safe_dict(prediction.get("prediction"))
    values: list[tuple[str, str]] = []
    values.extend(("risk_signals", str(item)) for item in safe_list(body.get("risk_signals")))
    values.extend(("tools", str(item)) for item in safe_list(body.get("required_tools")))
    values.extend(
        ("routing_decisions", str(item))
        for item in safe_list(body.get("routing_decisions"))
    )
    for action in safe_list(body.get("candidate_actions")):
        if isinstance(action, dict) and action.get("action_id"):
            values.append(("required_actions", str(action["action_id"])))
    for action in safe_list(body.get("blocked_actions")):
        if isinstance(action, dict) and action.get("blocked_action_id"):
            values.append(("blocked_actions", str(action["blocked_action_id"])))
    for confirmation in safe_list(body.get("missing_confirmations")):
        if isinstance(confirmation, dict) and confirmation.get("confirmation_id"):
            values.append(
                ("missing_confirmations", str(confirmation["confirmation_id"]))
            )
    for layer, trace_layer in iter_trace_layers(prediction.get("trace", {})):
        objects = (
            safe_list(trace_layer.get("matches"))
            or safe_list(trace_layer.get("results"))
            or safe_list(trace_layer.get("states"))
        )
        for item in objects:
            for topic in safe_list(safe_dict(item).get("supports", {}).get("evidence_topics")):
                values.append(("evidence_topics", str(topic)))
    return values


def validate_evidence_assets(
    predictions: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    rows = [item for item in predictions if isinstance(item, dict)]
    rule_total = rule_ids_valid = rule_sources = 0
    evidence_total = evidence_ids_valid = evidence_sources = 0
    state_total = state_ids_valid = state_freshness = 0
    action_total = supported_actions = 0
    support_total = support_valid = 0
    citation_total = citation_valid = 0
    taxonomy_total = taxonomy_valid = 0
    diagnostics: list[dict[str, Any]] = []

    for prediction in rows:
        case_id = str(prediction.get("case_id") or "unknown")
        trace = safe_dict(prediction.get("trace"))
        body = safe_dict(prediction.get("prediction"))
        rules = safe_list(get_trace_layer(trace, "rule_evidence_layer").get("matches"))
        evidence = safe_list(
            get_trace_layer(trace, "knowledge_evidence_layer").get("results")
        )
        states = safe_list(get_trace_layer(trace, "dynamic_state_layer").get("states"))
        rule_ids = {
            str(item.get("rule_id"))
            for item in rules
            if isinstance(item, dict) and _valid_id(item.get("rule_id"))
        }
        evidence_ids = {
            str(item.get(key))
            for item in evidence
            if isinstance(item, dict)
            for key in ("evidence_id", "chunk_id")
            if _valid_id(item.get(key))
        }
        state_ids = {
            str(item.get("state_id"))
            for item in states
            if isinstance(item, dict) and _valid_id(item.get("state_id"))
        }

        rule_total += len(rules)
        rule_ids_valid += sum(
            _valid_id(safe_dict(item).get("rule_id")) for item in rules
        )
        rule_sources += sum(
            _valid_id(
                safe_dict(safe_dict(item).get("source")).get("source_id")
            )
            and _valid_id(
                safe_dict(safe_dict(item).get("source")).get("content_hash")
            )
            for item in rules
        )

        evidence_total += len(evidence)
        evidence_ids_valid += sum(
            _valid_id(safe_dict(item).get("evidence_id"))
            and _valid_id(safe_dict(item).get("chunk_id"))
            for item in evidence
        )
        evidence_sources += sum(
            _valid_id(safe_dict(item).get("source_id"))
            and _valid_id(
                safe_dict(safe_dict(item).get("source")).get("content_hash")
            )
            for item in evidence
        )

        state_total += len(states)
        state_ids_valid += sum(
            _valid_id(safe_dict(item).get("state_id")) for item in states
        )
        state_freshness += sum(
            str(safe_dict(item).get("timestamp") or "unknown") != "unknown"
            and safe_dict(item).get("confidence") is not None
            and isinstance(safe_dict(item).get("is_stale"), bool)
            for item in states
        )

        case_invalid_refs: list[dict[str, str]] = []
        for action in safe_list(body.get("candidate_actions")):
            if not isinstance(action, dict):
                continue
            action_total += 1
            references = [
                ("supporting_rule_ids", identifier, rule_ids)
                for identifier in safe_list(action.get("supporting_rule_ids"))
            ]
            references.extend(
                ("supporting_evidence_chunk_ids", identifier, evidence_ids)
                for identifier in safe_list(
                    action.get("supporting_evidence_chunk_ids")
                )
            )
            references.extend(
                ("supporting_state_ids", identifier, state_ids)
                for identifier in safe_list(action.get("supporting_state_ids"))
            )
            if references:
                supported_actions += 1
            for field, identifier, valid_ids in references:
                support_total += 1
                if str(identifier) in valid_ids:
                    support_valid += 1
                else:
                    case_invalid_refs.append(
                        {
                            "field": field,
                            "identifier": str(identifier),
                        }
                    )

        citations = safe_list(
            safe_dict(body.get("final_response")).get("citations")
        )
        for citation in citations:
            identifier = (
                safe_dict(citation).get("evidence_id")
                if isinstance(citation, dict)
                else citation
            )
            citation_total += 1
            if str(identifier) in evidence_ids:
                citation_valid += 1

        for kind, value in _taxonomy_values(prediction):
            taxonomy_total += 1
            if canonical_id(kind, value) == value:
                taxonomy_valid += 1

        exporter_diagnostics = safe_dict(prediction.get("diagnostics"))
        if (
            case_invalid_refs
            or safe_dict(exporter_diagnostics.get("unmapped_fields"))
            or safe_dict(exporter_diagnostics.get("ignored_legacy_metadata"))
            or safe_list(exporter_diagnostics.get("invalid_citation_ids"))
            or safe_list(exporter_diagnostics.get("missing_supports"))
        ):
            diagnostics.append(
                {
                    "case_id": case_id,
                    "invalid_support_references": case_invalid_refs,
                    "unmapped_fields": safe_dict(
                        exporter_diagnostics.get("unmapped_fields")
                    ),
                    "ignored_legacy_metadata": safe_dict(
                        exporter_diagnostics.get("ignored_legacy_metadata")
                    ),
                    "invalid_citation_ids": safe_list(
                        exporter_diagnostics.get("invalid_citation_ids")
                    ),
                    "missing_supports": safe_list(
                        exporter_diagnostics.get("missing_supports")
                    ),
                }
            )

    action_support_coverage = _rate(supported_actions, action_total)
    citation_existence_rate = _rate(
        support_valid + citation_valid,
        support_total + citation_total,
    )
    taxonomy_consistency_rate = _rate(taxonomy_valid, taxonomy_total)
    functional_accuracy_gaps: list[dict[str, Any]] = []
    if action_support_coverage < 1.0:
        functional_accuracy_gaps.append(
            {
                "issue_type": "functional_accuracy_gap",
                "module": "Agent Brain",
                "description": (
                    "Some canonical candidate actions have no valid rule, "
                    "evidence, or dynamic-state support reference."
                ),
                "suggested_future_fix": (
                    "Review each unsupported action family and attach only "
                    "semantically valid existing support IDs."
                ),
                "requires_human_review": True,
            }
        )
    if evidence_total and citation_total == 0:
        functional_accuracy_gaps.append(
            {
                "issue_type": "functional_accuracy_gap",
                "module": "Composer",
                "description": (
                    "Retrieved evidence exists, but the normalized final "
                    "briefings expose no explicit evidence citations."
                ),
                "suggested_future_fix": (
                    "Add a provenance-preserving Composer citation adapter "
                    "after human review of citation relevance."
                ),
                "requires_human_review": True,
            }
        )
    if any(item.get("unmapped_fields") for item in diagnostics):
        functional_accuracy_gaps.append(
            {
                "issue_type": "functional_accuracy_gap",
                "module": "SAFE-Router / Agent Brain",
                "description": (
                    "Legacy signals or confirmations remain outside the v1 "
                    "controlled vocabulary and are retained in diagnostics."
                ),
                "suggested_future_fix": (
                    "Adjudicate whether recurring unmapped values require a "
                    "new canonical ID or a reviewed alias."
                ),
                "requires_human_review": True,
            }
        )
    return {
        "benchmark": "FireAgent-Bench v1",
        "validation": "evidence_asset_contract_v1",
        "prediction_count": len(rows),
        "metrics": {
            "rule_id_validity_rate": _rate(rule_ids_valid, rule_total),
            "rule_source_traceability_rate": _rate(rule_sources, rule_total),
            "evidence_id_validity_rate": _rate(
                evidence_ids_valid, evidence_total
            ),
            "evidence_source_traceability_rate": _rate(
                evidence_sources, evidence_total
            ),
            "dynamic_state_id_validity_rate": _rate(
                state_ids_valid, state_total
            ),
            "dynamic_state_freshness_coverage": _rate(
                state_freshness, state_total
            ),
            "cross_layer_alignment_rate": _rate(
                support_valid, support_total
            ),
            "action_support_coverage": action_support_coverage,
            "unsupported_action_rate": 1.0 - action_support_coverage,
            "citation_existence_rate": citation_existence_rate,
            "hallucinated_citation_rate": 1.0 - citation_existence_rate,
            "taxonomy_consistency_rate": taxonomy_consistency_rate,
        },
        "counts": {
            "rules": rule_total,
            "evidence": evidence_total,
            "dynamic_states": state_total,
            "actions": action_total,
            "support_references": support_total,
            "citations": citation_total,
            "taxonomy_values": taxonomy_total,
        },
        "diagnostics": diagnostics,
        "functional_accuracy_gaps": functional_accuracy_gaps,
        "safety_notice": (
            "Structural asset validation only; it does not establish evidence "
            "relevance, operational correctness, or real-world authorization."
        ),
    }
