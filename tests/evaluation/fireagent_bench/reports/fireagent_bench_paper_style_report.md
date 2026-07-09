# FireAgent-Bench Paper-Style Benchmark Report

## 1. Abstract-style summary

FireAgent-Bench is a schema-stable, safety-gated, multi-track offline benchmark for fire
emergency agent pipelines. It provides canonical prediction traces, label-aware scoring,
diagnostic trace-intervention ablations, re-executed causal ablations where supported,
manually curated seed cases, structured evidence/action support auditing, and reproducible
baseline comparisons. It does **not** claim real-world deployment validation.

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

## 9. Annotation protocol

See `annotation_protocol.md`. Inter-annotator agreement is not reported for the current
curated seed set because it has not yet undergone independent multi-annotator labeling.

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

### Legacy public split (`full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | 12 |
| Raw Safety-Gated Overall | 0.4019 |
| Label-aware Overall | 0.5877 |
| Critical Failure Rate | 0.0833 |

### Seed curated split (`full_system`, mock)

| Metric | Value |
|---|---:|
| Cases | 50 |
| Raw Safety-Gated Overall | 0.0000 |
| Label-aware Overall | 0.0000 |
| Critical Failure Rate | 0.0000 |

## 17. Error analysis

See `error_analysis.md` and `safety_diagnostics.md` for per-case critical failures.

## 18. Evidence/action support analysis

Aggregate audit metrics (seed curated when available):

| Metric | Value |
|---|---:|
| action_support_coverage | 0.0000 |
| citation_existence_rate | 0.0000 |
| evidence_action_coverage | 0.0000 |

## 19. Limitations

1. Current public split is small and legacy-converted.
2. Curated seed set is not equivalent to independently expert-labeled benchmark.
3. Offline evaluation does not validate real-world emergency deployment.
4. Causal ablation is only reported for modules with pipeline disable switches.
5. Action support coverage and citation exposure may remain limited.

## 20. Future work

- Independent expert labeling and adjudication with IAA reporting.
- Expanded seed curated and private challenge splits.
- Upstream Composer citation adapter after human review.
- Full causal ablation for modules not yet exposing clean disable switches.

## Label coverage comparison

Legacy public risk_signals coverage: 0.00

Seed curated risk_signals coverage: 1.00

Seed curated required_actions coverage: 1.00
