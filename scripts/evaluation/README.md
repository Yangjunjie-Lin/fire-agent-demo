# Evaluation Scripts

## Recommended entrypoints

```powershell
python scripts/run_scenario.py `
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl `
  --evaluate `
  --output outputs/manual/test_public_evaluation.json

python scripts/evaluation/fireagent_bench/compare_methods.py --llm-mode mock

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py `
  --config configs/experiments/paper_v1.yaml `
  --preflight-only `
  --require-clean-start
```

FireAgent-Bench v1 is the canonical evaluation protocol. See `docs/en/evaluation/fireagent_bench/`.

## Structure

```text
scripts/evaluation/
├── fireagent_bench/     # benchmark, compare_methods, artifact freeze
├── brain_router/        # SAFE-Router module eval
├── full_pipeline/       # e2e / ablation helpers
├── interop/             # firebench-interop-v1
├── module_tracks/       # module-track reports (if present)
└── legacy/              # archived; not mainline
```

## SAFE-Router module eval

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

## Full-pipeline helpers

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

## Interop

```powershell
python scripts/evaluation/interop/reproduce_controlled_comparison.py --mode formal --model-id mock_offline ...
```

`legacy_internal_aggregate` is an internal aggregate — not an external holdout.

## Boundary

Local research evaluation only. `real_world_execution_allowed=false`. No foundation-model fine-tuning.
