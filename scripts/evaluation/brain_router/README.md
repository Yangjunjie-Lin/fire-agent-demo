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

## Metrics

The script reports feature accuracy, required-tool precision/recall/F1, deferred-tool precision/recall/F1, routing-decision precision/recall/F1, over-routing, HITL routing rates, degraded-mode checks, capability-gap checks, explainability, and category breakdown.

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
4. Compare against `safe_router_quality_targets.json`.
