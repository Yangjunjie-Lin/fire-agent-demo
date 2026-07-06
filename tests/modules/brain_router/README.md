# SAFE-Router module tests

This folder contains tests for the **Safety-Aware Fire Emergency Router / SAFE-Router** module.

## Module under test

```text
src/fire_agent_demo/agent/supervisor_brain.py
src/fire_agent_demo/agent/supervisor.py
```

`run_supervisor_agent()` is kept as a compatibility entrypoint, while `run_safe_router()` is the explicit SAFE-Router entrypoint.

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

It also checks key safety behavior such as visual capability deferral and manual-confirmation routing.

```text
test_safe_router_evaluation_data.py
```

Checks the human-reference evaluation dataset used by SAFE-Router:

```text
tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl
```

It verifies case count, schema, category coverage, and critical guard expectations.

## How to run

```powershell
python -m unittest discover tests/modules/brain_router -v
```

For the full module suite:

```powershell
python -m unittest discover tests/modules -v
```

## Review path

1. Read this README.
2. Inspect `test_safe_router_contract.py` for runtime behavior.
3. Inspect `test_safe_router_evaluation_data.py` for reference-data quality checks.
4. Inspect `tests/evaluation/data/brain_router/README.md` for evaluation data and output files.
