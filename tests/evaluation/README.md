# Evaluation test assets

This directory stores evaluation-related assets used by tests and evaluation scripts.

## Structure rule

Module-specific evaluation data must live under:

```text
tests/evaluation/data/<module_name>/
```

The root of `tests/evaluation/` should only contain general documentation or shared evaluation test assets.

## Current subdirectories

```text
data/
```

Stores module-specific reference datasets, generated result schemas, quality targets, and generated evaluation outputs.

## Review guideline

For a single module review, go directly to `tests/evaluation/data/<module_name>/README.md`.

For whole-flow data-transfer evaluation, run:

```powershell
python -m unittest tests.evaluation.test_full_pipeline_ablation_flow -v
```

This test runs the current full pipeline once, then performs offline deepcopy ablations on the produced payload to verify that each module handoff has a measurable role. It does not modify functional code, write processed assets, or authorize real-world execution.

For the 300-scenario full-pipeline ablation result, run:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

The generated result is written to `tests/evaluation/data/full_pipeline/full_pipeline_ablation_results.json`.
