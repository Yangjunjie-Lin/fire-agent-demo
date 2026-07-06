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
