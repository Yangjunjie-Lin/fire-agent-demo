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

## Current repair status

The current round is **case-level precision repair** after decision metric calibration. It targets the previous six failed cases by tightening router boundaries and fixing one reference inconsistency.

The repair focuses on:

```text
4C should require explicit state / smoke / route / electrical conditions, not fire alone
4B should not be triggered by operational personnel wording alone
SAFE_DYNAMIC_007 should not require 4B when its expected decisions only require 4C/HITL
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

Backward-compatible decision metrics are still reported but are not the v3 primary target:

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

## Why this calibration exists

SAFE-Router intentionally emits optional status records such as `4B_optional`, `4C_optional`, and `HITL_recorded_optional` to make the routing trace reviewable. Treating those optional records as false-positive critical decisions makes precision look artificially low. The v3 metric split keeps positive required decisions strict while evaluating optional records through consistency.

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
4. Use `scenario_tool_*` for tool-routing quality.
5. Use `required_routing_decision_*` and `optional_decision_consistency` for decision quality.
6. Confirm the repaired cases are no longer in `failed_cases`.
7. Use legacy and critical metrics only for backward comparison.
8. Compare the calibrated summary against `safe_router_quality_targets.json`.
