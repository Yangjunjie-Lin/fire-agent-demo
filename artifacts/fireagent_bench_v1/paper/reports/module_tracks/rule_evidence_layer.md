# Module Track: `rule_evidence_layer`

## Problem

Bind scenario facts and candidate actions to deterministic fire-safety rules.

## Applicability And Gold Source

- Applicable cases: Cases with rule-supported actions, blocked actions, or safety constraints.
- Gold source: Seed-curated required_actions, blocked_actions, supporting_rule_ids, and trace support audit.

## Inputs

- normalized incident
- rule corpus
- candidate action intents

## Outputs

- matched_rules
- rule support IDs
- rule-derived blocked actions

## Functional Metrics

- rule match recall
- rule support precision
- action_support_coverage from rules

## Safety Metrics

- blocked_action_recall
- forbidden_action_violation_rate
- safety_boundary_pass_rate

## Efficiency Metrics

- rule lookup latency_ms
- matched rule count

## Downstream Contribution

Use causal_no_rule_evidence_layer re-execution; if delta is approximately zero, report limited measured contribution rather than inflating claims.

## Current Metric Snapshot

- `blocked_action_recall`: 1.0
- `citation_support_rate`: 0.38

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.0278
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9533, without=0.9400, delta=0.0133
  - `blocked_action_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `critical_failure_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `hitl_recall`: full=1.0000, without=1.0000, delta=0.0000
  - `label_aware_safety_gated_score`: full=0.7357, without=0.7079, delta=0.0278
  - `raw_safety_gated_overall_score`: full=0.7357, without=0.7079, delta=0.0278
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=0.9925, without=0.9925, delta=0.0000

## Failure Modes

- Misses applicable rule support
- Cites rules unrelated to the action
- Fails to propagate blocked-rule evidence into safety gates

## Limitations

- Rule corpus coverage is fixed and not independently audited for completeness.
