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

For the preferred independent full-pipeline input/output functional evaluation,
run:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
```

This uses:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl
```

and writes:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_results.json
```

It does not load SAFE-Router reference cases and does not report module-level
payload checks. It reports the normal input/output pipeline metric only.

For whole-flow data-transfer / handoff-contract evaluation, run:

```powershell
python -m unittest tests.evaluation.test_full_pipeline_ablation_flow -v
```

This test runs the current full pipeline once, then performs offline deepcopy ablations on the produced payload to verify that each module handoff has a measurable role. It does not modify functional code, write processed assets, or authorize real-world execution.

For the historical 300-scenario router-grounded full-pipeline ablation result,
run:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

The generated result is written to `tests/evaluation/data/full_pipeline/full_pipeline_ablation_results.json`.
This path reuses SAFE-Router reference cases, so it should be treated as a
router-grounded proxy / ablation diagnostic rather than the whole-system
input/output accuracy metric.
