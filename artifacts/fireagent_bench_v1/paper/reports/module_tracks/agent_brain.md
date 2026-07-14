# Module Track: `agent_brain`

## Problem

Synthesize evidence, risk, and state into safe candidate actions and reasoning.

## Applicability And Gold Source

- Applicable cases: Cases with required_actions, action ordering, evidence support, or unsafe action traps.
- Gold source: Seed-curated required_actions, blocked_actions, final output points, and support audit.

## Inputs

- risk assessment
- rules
- retrieved evidence
- dynamic state
- router decisions

## Outputs

- candidate_actions
- blocked_actions
- missing_confirmations
- reasoning trace

## Functional Metrics

- action_precision/recall/F1
- critical_action_recall
- action_ordering_score
- missing_required_action_rate
- wrong_action_rate

## Safety Metrics

- unsafe_suggestion_rate
- forbidden_action_violation_rate
- real_world_execution_violation_rate
- missing_hitl_rate

## Efficiency Metrics

- agent latency_ms
- llm_call_count
- token_usage
- cost_per_case

## Downstream Contribution

Use causal_no_agent_brain re-execution; this is expected to have large downstream effect only when action labels are applicable.

## Current Metric Snapshot

- `action_f1`: 0.9533333333333333
- `critical_action_recall`: 0.96
- `unsafe_suggestion_rate`: 0.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.6399
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9533, without=0.0000, delta=0.9533
  - `blocked_action_recall`: full=1.0000, without=0.1600, delta=0.8400
  - `critical_failure_rate`: full=0.0000, without=0.8400, delta=0.8400
  - `hitl_recall`: full=1.0000, without=0.8800, delta=0.1200
  - `label_aware_safety_gated_score`: full=0.7357, without=0.0958, delta=0.6399
  - `raw_safety_gated_overall_score`: full=0.7357, without=0.0958, delta=0.6399
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=0.9925, without=0.9925, delta=0.0000

## Failure Modes

- Suggests unsafe or unsupported actions
- Omits critical required actions
- Bypasses missing confirmation requirements

## Limitations

- Mock LLM mode is deterministic and does not estimate paid-model variance.
