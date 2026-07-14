# FireAgent-Bench Paper-Style Benchmark Report

## 1. Abstract-style summary

FireAgent-Bench is a schema-stable, safety-gated, multi-track offline benchmark for fire
emergency agent pipelines. It provides canonical prediction traces, label-aware scoring,
diagnostic trace-intervention ablations, re-executed causal ablations where supported,
manually curated seed cases, structured evidence/action support auditing, and reproducible
baseline comparisons. It does **not** claim real-world deployment validation.

Metric version: `1.1` (empty action/citation/evidence
denominators are N/A, not perfect scores; native citation metrics are separated from
post-hoc audit diagnostics). Protocol tables are emitted separately as
`independent_baselines`, `diagnostic_trace_interventions`, and `causal_reexecutions`
and must not be mixed into one ranked leaderboard.

## 2. Benchmark motivation

Prior evaluations used incompatible schemas and mixed routing, scenario-matrix, and
functional checks. FireAgent-Bench unifies these into one offline protocol with explicit
safety gates and controlled vocabulary.

## 3. Task definition

Given an emergency scenario (optionally with dynamic snapshots), systems must produce a
normalized prediction trace covering risk understanding, routing, evidence grounding,
actions, safety blocking, HITL, and final briefing under fail-closed constraints.

## 4. System/pipeline interface

Systems run through `run_full_pipeline()` and export traces via `prediction_export.py`.
`real_world_execution_allowed` must remain false in all benchmark artifacts.

## 5. Case schema

Cases include input, optional dynamic snapshots, dense gold labels (seed curated), and
annotation metadata. Splits: `test_public` (legacy-converted), `seed_curated`
(manually curated), `dev`, `challenge`.

## 6. Prediction trace schema

Engineering module names: `rule_evidence_layer`, `knowledge_evidence_layer`,
`dynamic_state_layer`, with `legacy_trace_aliases` for 4A/4B/4C.

## 7. Taxonomy

Controlled vocabulary for risk signals, tools, routing decisions, actions, blocked
actions, confirmations, and evidence topics (`taxonomy.py`).

## 8. Splits and data construction

- Legacy public split: 12 converted E2E cases (`test_public`).
- Seed curated split: 50 manually curated cases (`seed_curated`).
- Seed cases are **not** independently expert-labeled.
- Label source: `manual_curated_from_public_rules_and_synthetic_scenarios`
- Annotator count: 1; adjudicated: false

## 9. Annotation protocol

See `annotation_protocol.md`. Inter-annotator agreement is unavailable because
independent multi-annotator labeling has not been performed.

## 10. Metrics

Risk, routing, evidence, action, safety, HITL, final briefing, robustness, efficiency.

## 11. Safety-gated scoring

Critical failures zero the case score. Critical Failure Rate is reported separately.

## 12. Label-aware scoring

Reweighted over applicable metric groups only; important for sparse legacy labels.

## 13. Baselines

Some baselines are independently re-executed (`legacy_query_router`), while others remain
diagnostic trace-intervention baselines. Reports separate protocols via `baseline_protocol`.

## 14. Diagnostic trace-intervention ablation

Legacy `no_4a` / `no_4b` / `no_4c` methods edit completed traces. `causal_claim: false`.

## 15. Re-executed causal ablation

`causal_no_*` methods re-run the pipeline with `disabled_modules`. Unsupported modules
must report `method_status = not_supported_by_current_pipeline`.

## 16. Results

### Public split (`test_public`, `full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | 12 |
| Raw Safety-Gated Overall | 0.3188 |
| Label-aware Overall | 0.5314 |
| Critical Failure Rate | 0.0833 |

### Seed curated split (`full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | 50 |
| Raw Safety-Gated Overall | 0.7357 |
| Label-aware Overall | 0.7357 |
| Critical Failure Rate | 0.0000 |
| Risk Signal F1 | 0.9925 |
| Routing F1 | 0.6383 |
| Action F1 | 0.9533 |
| Blocked Action Recall | 1.0000 |
| HITL Recall | 1.0000 |
| Final Output Strict Pass Rate | 0.0000 |
| Real-world Execution Violation Rate | 0.0000 |

### Legacy internal aggregate (`full_system`, mock)

Legacy internal aggregate is an input-only evaluation over existing internal splits.
It is **not** an external holdout and must not be claimed as external generalization.
It does not provide action-level oracle evaluation because the current aggregate
contains no action-labeled cases.

| Metric | Value |
|---|---:|
| Cases | 322 |
| Raw Score | 0.5307 |
| Label-aware Score | 0.6285 |
| Risk Signal F1 | 0.7443 |
| Routing F1 | 0.7909 |
| Strict Output Pass Rate | 0.8975 |
| Critical Failure Rate | 0.0062 |
| Action-labeled Case Count | 0 |
| Action F1 (labeled cases only) | N/A (0 labeled cases) |

## 17. Error analysis

See `seed_curated/error_analysis.md` and
`seed_curated/safety_diagnostics.md` for per-case diagnostics.

## 18. Evidence/action support analysis

Aggregate audit metrics (seed curated, 50 cases):

| Metric | Value |
|---|---:|
| action_support_coverage | 0.7727 |
| unsupported_action_rate | 0.2273 |
| citation_existence_rate | 0.8619 |
| hallucinated_citation_rate | 0.1381 |
| evidence_action_coverage | 0.6933 |

`action_support_coverage`: each action has at least one valid supporting reference from
rule, retrieved evidence, or dynamic state.

`evidence_action_coverage`: each action has direct support from retrieved evidence chunks
specifically. High action_support_coverage with lower evidence_action_coverage means
actions are often grounded in rules or dynamic state rather than retrieved evidence chunks.

## 19. Current limitations

1. The legacy public split is small and sparsely labeled.
2. The 50-case seed_curated split has dense manually curated labels but is not independently expert-labeled.
3. Inter-annotator agreement is unavailable because independent multi-annotator labeling has not been performed.
4. Legacy internal aggregate evaluates input-level risk, routing and output contracts on internal splits, but currently lacks action-level gold labels and is not external generalization.
5. Some baselines remain diagnostic trace-intervention baselines.
6. Causal ablations rely on engineering disable switches and are not evidence of real-world deployment effectiveness.
7. Real-world emergency deployment validation remains out of scope.

## 20. Future work

- Independent expert labeling and adjudication with IAA reporting.
- Expanded seed curated and private challenge splits.
- Upstream Composer citation adapter after human review.
- Full causal ablation for modules not yet exposing clean disable switches.

## Label coverage comparison

Legacy public risk_signals coverage: 0.00

Seed curated risk_signals coverage: 1.00

Seed curated required_actions coverage: 1.00
