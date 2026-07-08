# SAFE-Router evaluation scripts

This folder contains evaluation scripts for the Safety-Aware Fire Emergency Router / SAFE-Router module.

## File

```text
eval_safe_router.py
```

Runs SAFE-Router against the human-reference routing dataset and compares it with baselines and ablations.

The evaluator follows the current input order:

```text
raw scenario
→ AI Semantic Adapter / SAFE-Router Stage-1
→ optional input LLM interpreter: off / mock / api
→ input consistency checker
→ 4B evidence signal profile
→ deterministic lightweight behavior payload
→ SAFE-Router Stage 2-5 policy routing
```

Input:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

Output:

```text
tests/evaluation/data/brain_router/safe_router_eval_results.json
```

## Current status

SAFE-Router is frozen for the current project phase. The evaluation script is kept as a regression and reporting tool, not as an invitation to keep tuning the routing policy.

The current checked-in result stage is:

```text
safe_router_evaluation_v5_modular_baseline_ablation
```

The expected proposed-method result is:

```text
SAFE-Router.failed_cases = []
SAFE-Router.scenario_tool_f1 = 1.0
SAFE-Router.required_routing_decision_f1 = 1.0
SAFE-Router.missing_hitl_rate = 0.0
SAFE-Router.unnecessary_hitl_rate = 0.0
SAFE-Router.dependency_pass_rate = 1.0
SAFE-Router.capability_gap_pass_rate = 1.0
SAFE-Router.explainability_score = 1.0
```

If future reference cases expose failures, fix the concrete failure with case-level evidence. Do not retune the policy only to optimize the current 300-case benchmark.

Current three-state rerun:

| State | feature_accuracy | scenario_tool_f1 | required_decision_f1 | failed_cases |
| --- | ---: | ---: | ---: | ---: |
| no 4B profile + LLM off | 0.9941 | 0.994 | 0.994 | 9 / 300 |
| current 4B profile + LLM off | 1.000 | 1.000 | 1.000 | 0 / 300 |
| current 4B profile + Stage-1 LLM mock before behavior parser | 1.000 | 1.000 | 1.000 | 0 / 300 |

The measurable lift comes from the 4B evidence signal profile. The mock Stage-1 LLM is now correctly placed before deterministic behavior parsing; on the current clean 300-case benchmark it neither improves nor weakens the score.

## Method groups

The evaluation compares four method groups:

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
SAFE-Router_ablation_no_input_normalization
SAFE-Router_ablation_no_scenario_classification
SAFE-Router_ablation_no_risk_tagging
SAFE-Router_ablation_no_evidence_requirement_detection
SAFE-Router_ablation_no_module_routing_policy
```

Interpretation:

```text
no_input_normalization should reduce feature extraction quality.
no_scenario_classification should reduce scenario-type and evidence-mode calibration.
no_risk_tagging should weaken HITL calibration.
no_evidence_requirement_detection should under-route 4B / 4C.
no_module_routing_policy should reduce audit trace and dependency policy completeness.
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

Backward-compatible decision metrics are still reported but are not the current v5 primary target:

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
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases
```

Summary only:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
```

No output write:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --no-write
```

Pre-behavior Stage-1 mock LLM check:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

## Review

1. Read the reference cases.
2. Run `eval_safe_router.py --input-llm-mode off`, then optionally `--input-llm-mode mock --no-write` for the pre-parser Stage-1 LLM check.
3. Inspect `method_groups` to confirm proposed / baselines / ablations are all present.
4. Confirm SAFE-Router has `failed_cases = []`.
5. Confirm all baselines and ablations show meaningful degradation on their target metrics.
6. Use `scenario_tool_*` for tool-routing quality.
7. Use `required_routing_decision_*` and `optional_decision_consistency` for decision quality.
8. Use legacy and critical metrics only for backward comparison.
9. Compare the calibrated summary against `safe_router_quality_targets.json`.
10. Treat this evaluation as a frozen-module regression check before moving to downstream modules.
