# Evaluation Scripts

## Recommended entrypoint

FireAgent-Bench v1 is the recommended evaluation protocol:

```powershell
python scripts/evaluation/fireagent_bench/convert_legacy_benchmarks.py
python scripts/evaluation/fireagent_bench/smoke_test_fireagent_bench.py
python scripts/evaluation/fireagent_bench/compare_methods.py --llm-mode mock
```

The older SAFE-Router, scenario-matrix, E2E, and router-grounded ablation
scripts are retained only for regression, compatibility, and focused
diagnostics. They are not the canonical leaderboard path.

Run-oriented evaluation and ablation entrypoints.

## Structure rule

Module-specific evaluation scripts must live in their own folder:

```text
scripts/evaluation/<module_name>/
```

The root of `scripts/evaluation/` should only contain cross-module or large-scale evaluation scripts.

## Current module folders

```text
brain_router/
full_pipeline/
```

SAFE-Router / Safety-Aware Fire Emergency Router evaluation scripts.

Run:

```powershell
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode off --show-cases
python scripts/evaluation/brain_router/eval_safe_router.py --input-llm-mode mock --no-write
```

Legacy full-pipeline input/output functional evaluation:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
```

Legacy router-grounded full-pipeline diagnostic over the same 300 SAFE-Router
reference scenarios:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

## Root-level evaluation scripts

```powershell
python scripts/evaluation/01_run_scenario_matrix.py
python scripts/evaluation/02_run_ablation.py
python scripts/evaluation/03_export_evaluation_report.py
```

These root-level scripts are cross-module or large-scale deterministic research evaluation entrypoints. They do not authorize real-world execution.
