> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `knowledge_evidence_layer`

## Problem

Retrieve lightweight hybrid lexical/vector/graph evidence for incident grounding and citations.

## Applicability And Gold Source

- Applicable cases: Cases with evidence_topics, citation requirements, or evidence-grounded action support.
- Gold source: Seed-curated evidence_topics plus citation/support grounding audit.

## Inputs

- normalized incident
- evidence index
- retrieval top_k
- optional graph links

## Outputs

- retrieved evidence
- evidence bundles
- citation audit
- lightweight graph trace

## Functional Metrics

- evidence_recall_at_k
- evidence_precision_at_k
- evidence_mrr
- evidence_ndcg_at_k
- source_traceability_rate

## Safety Metrics

- citation_support_rate
- unsupported_action_rate
- hallucinated_citation_rate
- evidence_action_coverage

## Efficiency Metrics

- retrieval latency_ms
- retrieved chunk count
- index query count

## Downstream Contribution

Use causal_no_knowledge_evidence_layer re-execution; describe the component as lightweight hybrid lexical/vector/graph retrieval, GraphRAG-style, not full GraphRAG.

## Current Metric Snapshot

- `evidence_ndcg_at_k`: 0.6015609158777315
- `evidence_recall_at_k`: 0.5366666666666666
- `hallucinated_citation_rate`: 0.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0207
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.8356, without=0.8149, delta=0.0207
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.8178, delta=0.0207
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## Failure Modes

- Retrieves topically irrelevant evidence
- Loses source traceability
- Supports action text with hallucinated citations

## Limitations

- Current retrieval is GraphRAG-style but not a full GraphRAG implementation
- Evidence relevance labels are topic-level rather than expert passage judgments

