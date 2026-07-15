# Evaluation and Reproducibility

```bash
python scripts/evaluation/brain_router/eval_safe_router.py --no-write
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --agent-brain-mode llm_mock --no-write
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --agent-brain-mode llm_mock --no-write
```

The primary comparison is Deterministic Agent Brain versus Constrained LLM Agent Brain. Reports include action-selection precision/recall/F1, mandatory/blocked/confirmation retention, forbidden selection, evidence validity, Safety Checker rejection, validation failure, deterministic fallback, HITL/final-release correctness, boundary violations, latency/tokens/cost, and case-level diffs.

SAFE-Router causal ablations re-execute downstream stages with an explicit stage switch. Non-causal projections are labeled as diagnostics and excluded from causal tables.
