"""Stable contracts used by the resource administration projection."""

SCHEMA_VERSION = "fireagent-resource-admin-index-v1"
GRAPH_SCHEMA_VERSION = "fireagent-resource-graph-v1"
DASHBOARD_SCHEMA_VERSION = "fireagent-resource-dashboard-v1"

ASSET_TYPES = frozenset(
    {
        "source", "source_document", "document_version", "raw_asset", "clean_text",
        "rule", "safety_constraint", "sop_template", "evidence_chunk", "entity",
        "kg_triple", "dynamic_state_schema", "dynamic_state_snapshot",
        "resource_bundle", "runtime_config", "review_item", "dataset",
        "experiment_run", "evaluation_report", "freeze_snapshot",
        "dynamic_state_field", "dynamic_policy", "reviewer", "review_decision",
        "action_definition", "scenario_type", "risk_tag",
    }
)

RELATION_TYPES = frozenset(
    {
        "HAS_VERSION", "PRODUCES", "CHUNKED_INTO", "DERIVED_FROM", "SUPPORTS",
        "MENTIONS", "CONNECTS", "APPLIES_TO", "REQUIRES", "BLOCKS", "INCLUDES",
        "REVIEWS", "DECIDED_BY", "SUPERSEDES", "USES_BUNDLE", "USES_RUNTIME",
        "USES_DATASET", "PRODUCES_REPORT", "FREEZES", "HAS_QUALITY_ISSUE",
        "DEFINES", "CONFORMS_TO",
    }
)

GRAPH_PREFIXES = {
    "source": "source", "source_document": "document", "document_version": "document_version",
    "raw_asset": "raw", "clean_text": "clean", "rule": "rule",
    "safety_constraint": "constraint", "sop_template": "sop",
    "evidence_chunk": "chunk", "entity": "entity", "kg_triple": "triple",
    "dynamic_state_schema": "dynamic_schema", "dynamic_state_snapshot": "dynamic",
    "resource_bundle": "bundle", "runtime_config": "runtime", "review_item": "review",
    "dataset": "dataset", "experiment_run": "experiment", "evaluation_report": "report",
    "freeze_snapshot": "freeze", "dynamic_state_field": "dynamic_field",
    "dynamic_policy": "dynamic_policy", "reviewer": "reviewer",
    "review_decision": "review_decision", "action_definition": "action",
    "scenario_type": "scenario", "risk_tag": "risk_tag",
}

INDEXED_JSONL_FILES = {
    "stable_rules.jsonl": "rule",
    "safety_constraints.jsonl": "safety_constraint",
    "sop_templates.jsonl": "sop_template",
    "evidence_chunks.jsonl": "evidence_chunk",
    "chunks.jsonl": "evidence_chunk",
    "kg_evidence_chunks.jsonl": "evidence_chunk",
    "triples.jsonl": "kg_triple",
    "kg_triples.jsonl": "kg_triple",
    "entities.jsonl": "entity",
}

ID_FIELDS = {
    "rule": ("rule_id", "id"),
    "safety_constraint": ("constraint_id", "id"),
    "sop_template": ("sop_id", "template_id", "id"),
    "evidence_chunk": ("chunk_id", "id"),
    "kg_triple": ("triple_id", "id"),
    "entity": ("entity_id", "id"),
}

SEVERITIES = ("critical", "high", "medium", "low", "info")
