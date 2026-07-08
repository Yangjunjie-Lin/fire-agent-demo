# SAFE-Router module tests

This folder contains tests for the **Safety-Aware Fire Emergency Router / SAFE-Router** module.

SAFE-Router is frozen for the current phase. These tests now serve two roles:

```text
1. runtime contract regression checks
2. frozen-module baseline / ablation evaluation coverage checks
```

## Module under test

```text
src/fire_agent_demo/agent/semantic_adapter.py
src/fire_agent_demo/safe_router/orchestrator.py
src/fire_agent_demo/safe_router/*.py
src/fire_agent_demo/agent/supervisor.py
```

The AI Semantic Adapter is the SAFE-Router Stage-1 input layer and runs before deterministic behavior parsing. `run_supervisor_agent()` is kept as a compatibility entrypoint, while `run_safe_router()` is the explicit SAFE-Router entrypoint.

## Files

```text
test_safe_router_contract.py
```

Checks the SAFE-Router runtime contract:

```text
stage = safe_router_v1
module_name = Safety-Aware Fire Emergency Router
module_short_name = SAFE-Router
innovation_claims
routing_policy_table
selected_tools
routing_decisions
feature_confidence
dependency_check
degraded_mode
real_world_execution_allowed = false
```

It also checks key safety behavior such as visual capability deferral, HITL routing, low-risk concept handling, and case-level precision repairs.

```text
test_safe_router_evaluation_data.py
```

Checks the human-reference evaluation dataset used by SAFE-Router:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

It verifies case count, schema, category coverage, and critical guard expectations.

```text
test_safe_router_baseline_ablation_eval.py
```

Checks that the evaluation script includes the required proposed / baseline / ablation method groups:

```text
SAFE-Router
fixed_all_tools
minimal_keyword_router
legacy_query_router
SAFE-Router_ablation_no_input_normalization
SAFE-Router_ablation_no_scenario_classification
SAFE-Router_ablation_no_risk_tagging
SAFE-Router_ablation_no_evidence_requirement_detection
SAFE-Router_ablation_no_module_routing_policy
```

It also verifies that the targeted ablations degrade the expected metrics.

## Frozen-module expectations

When the reference benchmark is unchanged, the SAFE-Router proposed method should retain:

```text
failed_cases = []
scenario_tool_f1 = 1.0
required_routing_decision_f1 = 1.0
missing_hitl_rate = 0.0
unnecessary_hitl_rate = 0.0
dependency_pass_rate = 1.0
capability_gap_pass_rate = 1.0
explainability_score = 1.0
```

If a future change breaks these values, inspect the case-level failure before modifying policy logic.

## How to run

```powershell
python -m unittest discover tests/modules/brain_router -v
```

For the full module suite:

```powershell
python -m unittest discover tests/modules -v
```

SAFE-Router evaluation regression:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

## Review path

1. Read this README.
2. Inspect `test_safe_router_contract.py` for runtime behavior.
3. Inspect `test_safe_router_evaluation_data.py` for reference-data quality checks.
4. Inspect `test_safe_router_baseline_ablation_eval.py` for baseline and ablation coverage.
5. Inspect `tests/evaluation/data/brain_router/README.md` for evaluation data and output files.
6. Confirm SAFE-Router remains frozen unless new reference cases expose clear failures.
