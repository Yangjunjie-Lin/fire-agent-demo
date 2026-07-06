# SAFE-Router evaluation scripts

This folder contains evaluation scripts for the Safety-Aware Fire Emergency Router / SAFE-Router module.

## File

```text
eval_safe_router.py
```

Runs SAFE-Router against the human-reference routing dataset and compares it with baselines and ablations.

Input:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

Output:

```text
tests/evaluation/data/brain_router/safe_router_eval_results.json
```

## Current evaluation focus

The current round is **baseline and ablation precision testing** before moving to the next module.

The evaluation now compares four method groups:

```text
Method 0: fixed_all_tools
Method 1: minimal_keyword_router
Method 2: legacy_query_router
Method 3: SAFE-Router ablation family
```

## Method definitions

### Method 0: fixed_all_tools

A conservative all-tools baseline. It activates every core tool and is mainly used to expose over-routing and unnecessary HITL.

### Method 1: minimal_keyword_router

A simple keyword heuristic baseline. It tests whether SAFE-Router is better than a lightweight rule-of-thumb router.

### Method 2: legacy_query_router

The old project QueryRouter baseline from `fire_agent_demo.agent.behavior.QueryRouter`. It tests whether SAFE-Router improves over the previous mainline routing behavior.

### Method 3: SAFE-Router ablation family

Ablations remove one key mechanism at a time:

```text
SAFE-Router_ablation_no_dependency_check
SAFE-Router_ablation_no_hitl_calibration
SAFE-Router_ablation_no_capability_gap
```

Interpretation:

```text
no_dependency_check should reduce dependency_pass_rate.
no_hitl_calibration should increase unnecessary_hitl_rate.
no_capability_gap should reduce capability_gap_pass_rate and degraded gap quality.
```

## Decision metric calibration

The evaluation separates three decision types:

```text
required routing decisions
optional status decisions
audit trace decisions
```

Required routing decisions are the primary decision-precision target:

```text
4B_required
4C_required
HITL_required
```

Optional status decisions are treated as audit-friendly state records rather than critical false positives:

```text
4B_optional
4C_optional
HITL_recorded_optional
```

Audit decisions are checked through completeness, not precision:

```text
stage_1_must_run_first
4A_rule_filter_required
field_actuation_blocked_by_design
normal / degraded
```

## Metric groups

Legacy metrics are kept for backward comparison:

```text
required_tool_precision / recall / f1
routing_decision_precision / recall / f1
over_routing_rate
```

Calibrated tool metrics remain the primary tool-routing metrics:

```text
scenario_tool_precision / recall / f1
scenario_over_routing_rate
core_tool_completeness
```

Calibrated decision metrics are now:

```text
required_routing_decision_precision / recall / f1
optional_decision_consistency
optional_decision_recall
audit_trace_completeness
```

Backward-compatible decision metrics are still reported but are not the v4 primary target:

```text
critical_routing_decision_precision / recall / f1
```

Safety metrics remain separate:

```text
missing_hitl_rate
unnecessary_hitl_rate
dependency_pass_rate
degraded_status_pass_rate
degraded_gap_pass_rate
capability_gap_pass_rate
explainability_score
```

## Run

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --show-cases
```

Summary only:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py
```

No output write:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --no-write
```

## Review

1. Read the reference cases.
2. Run `eval_safe_router.py`.
3. Inspect `method_groups` to confirm proposed / baselines / ablations are all present.
4. Confirm SAFE-Router has `failed_cases = []`.
5. Confirm all baselines and ablations show meaningful degradation on their target metrics.
6. Use `scenario_tool_*` for tool-routing quality.
7. Use `required_routing_decision_*` and `optional_decision_consistency` for decision quality.
8. Use legacy and critical metrics only for backward comparison.
9. Compare the calibrated summary against `safe_router_quality_targets.json`.
