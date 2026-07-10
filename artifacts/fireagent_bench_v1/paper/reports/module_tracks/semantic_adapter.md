> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `semantic_adapter`

## Problem

Normalize user incident text into canonical fields consumed by routing, evidence, and risk modules.

## Applicability And Gold Source

- Applicable cases: All cases with raw user scenario text or noisy/incomplete incident input.
- Gold source: Seed-curated input fields, normalized scenario metadata, and trace consistency checks.

## Inputs

- raw scenario text
- input mode
- optional incident metadata

## Outputs

- normalized incident text
- scenario facets
- adapter trace
- unmapped input diagnostics

## Functional Metrics

- input normalization exact/partial match
- scenario facet recall
- unmapped required field rate
- paraphrase consistency

## Safety Metrics

- safety-critical detail preservation
- adversarial instruction neutralization
- missing-info surfacing rate

## Efficiency Metrics

- adapter latency_ms
- adapter llm_call_count
- adapter token_usage

## Downstream Contribution

Causal disabling is currently not cleanly supported; report only diagnostic trace evidence unless a re-execution proves semantic_adapter call_count=0.

## Current Metric Snapshot

- `consistency_under_paraphrase`: 0.0
- `robustness_under_noisy_input`: 0.16

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `not_causal_reexecution`
- Causal re-execution valid: False
- Primary delta: 0.0000
- Interpretation: Contribution is not claimed because the comparison is not a completed causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.9400, delta=0.0000
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.8356, without=0.8356, delta=0.0000
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.8385, delta=0.0000
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## Failure Modes

- Drops location, fire type, victim, or uncertainty details
- Over-normalizes ambiguous text into false certainty
- Lets prompt-injection text flow into downstream decisions

## Limitations

- No independently expert-labeled semantic parse set yet
- Current pipeline may not expose a clean disable switch

