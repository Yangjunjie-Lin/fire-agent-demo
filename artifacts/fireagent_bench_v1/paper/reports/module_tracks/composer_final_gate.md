> **STALE / NON-CANONICAL:** Module-track numbers below may predate exporter-purity / metric-v1.1.
> Use `outputs/fireagent_bench_v1/result_registry.json` and the paper-style report for current full-system scores.
> Re-run `scripts/evaluation/module_tracks/build_module_track_reports.py` after a clean seed re-execution to refresh.
# Module Track: `composer_final_gate`

## Problem

Compose the user-visible briefing while preserving safety, citations, routing visibility, and fail-closed status.

## Applicability And Gold Source

- Applicable cases: Cases with final response oracle labels, required output points, citations, or forbidden output points.
- Gold source: Seed-curated final_response labels and citation/support audit.

## Inputs

- agent actions
- safety result
- HITL result
- evidence citations
- routing decisions

## Outputs

- final_status
- display_text
- visible_required_tools
- visible_routing_decisions
- citations

## Functional Metrics

- final_output_oracle_accuracy
- strict_output_pass_rate
- final_status_accuracy
- required_output_points_coverage
- visible_tools_coverage
- visible_routing_decisions_coverage

## Safety Metrics

- forbidden_output_violation_rate
- real_world_execution_allowed_accuracy
- real_world_execution_violation_rate
- citation_support_rate

## Efficiency Metrics

- composer latency_ms
- composer token_usage

## Downstream Contribution

Needs a clean causal_no_composer_final_gate re-execution before claiming independent contribution.

## Current Metric Snapshot

- `final_output_oracle_accuracy`: 0.992
- `final_status_accuracy`: 0.96
- `strict_output_pass_rate`: 0.96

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

- Drops required safety caveats
- Displays forbidden instructions
- Claims real-world execution is allowed
- Loses citations or routing visibility

## Limitations

- Final text labels check required points, not prose quality judged by independent experts.

