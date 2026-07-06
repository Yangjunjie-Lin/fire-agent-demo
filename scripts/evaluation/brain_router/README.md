# SAFE-Router evaluation scripts

This folder contains evaluation scripts for the Safety-Aware Fire Emergency Router / SAFE-Router module.

## File

```text
eval_safe_router.py
```

Runs SAFE-Router against the human-reference routing dataset and compares it with simple baselines.

Input:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

Output:

```text
tests/evaluation/data/brain_router/safe_router_eval_results.json
```

## Step 1 evaluation calibration

The evaluation now separates legacy broad metrics from calibrated module metrics.

Legacy metrics are kept for backward comparison:

```text
required_tool_precision / recall / f1
routing_decision_precision / recall / f1
over_routing_rate
```

Calibrated metrics are the primary metrics for SAFE-Router precision tuning:

```text
scenario_tool_precision / recall / f1
scenario_over_routing_rate
core_tool_completeness
critical_routing_decision_precision / recall / f1
audit_trace_completeness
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

## Why this calibration exists

SAFE-Router always emits core pipeline tools and audit trace decisions. Penalizing these as ordinary scenario-specific routing predictions makes precision look artificially low. The calibrated metrics separate:

```text
core tools vs scenario-activated tools
audit decisions vs critical routing decisions
```

This makes the next precision-improvement step easier to diagnose.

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
3. Inspect the generated result JSON.
4. Compare legacy metrics and calibrated metrics separately.
5. Compare the calibrated summary against `safe_router_quality_targets.json`.
