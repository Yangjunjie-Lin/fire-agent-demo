# SAFE-Router evaluation

SAFE-Router is fully deterministic. Its four causal switches disable scenario classification, risk tagging, evidence-requirement detection, or module-routing policy before downstream logic is re-executed.

```bash
python scripts/evaluation/brain_router/eval_safe_router.py --no-write
```

The canonicalization projection is explicitly labeled `diagnostic_non_causal_projection_no_canonicalization` and is excluded from the causal ablation group.
