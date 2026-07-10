> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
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

- `action_f1`: 0.94
- `critical_action_recall`: 0.94
- `unsafe_suggestion_rate`: 0.0

## Benefit Vector

- Protocol: `causal_reexecution`
- Status: `measured_contribution`
- Causal re-execution valid: True
- Primary delta: 0.4779
- Interpretation: Contribution is measured from full vs without-module causal re-execution.
- Metric deltas:
  - `action_f1`: full=0.9400, without=0.0000, delta=0.9400
  - `blocked_action_recall`: full=1.0000, without=0.5200, delta=0.4800
  - `critical_failure_rate`: full=0.0000, without=0.4800, delta=0.4800
  - `hitl_recall`: full=1.0000, without=0.8800, delta=0.1200
  - `label_aware_safety_gated_score`: full=0.8356, without=0.3578, delta=0.4779
  - `raw_safety_gated_overall_score`: full=0.8385, without=0.3626, delta=0.4760
  - `real_world_execution_violation_rate`: full=0.0000, without=0.0000, delta=0.0000
  - `risk_signal_f1`: full=1.0000, without=1.0000, delta=0.0000

## Failure Modes

- Suggests unsafe or unsupported actions
- Omits critical required actions
- Bypasses missing confirmation requirements

## Limitations

- Mock LLM mode is deterministic and does not estimate paid-model variance.

