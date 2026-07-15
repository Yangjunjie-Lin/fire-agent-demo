# Evaluation entry points

```bash
python scripts/evaluation/brain_router/eval_safe_router.py --no-write
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --agent-brain-mode llm_mock --no-write
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --agent-brain-mode llm_mock --no-write
python scripts/evaluation/fireagent_bench/compare_methods.py --agent-brain-mode llm_mock
```

SAFE-Router causal rows use true stage re-execution. The full-pipeline primary comparison is deterministic Agent Brain versus constrained LLM Agent Brain; `llm_mock` never calls a provider but passes through the production decision validator and merger.
