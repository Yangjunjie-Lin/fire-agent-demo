# External Baseline Comparison

Use `firebench-interop-v1` for architecture-neutral comparisons.

1. Export a runner bundle from the seed curated cases.
2. Give only the runner bundle to the baseline.
3. Have the baseline emit `predictions.json` in the canonical interop schema.
4. Evaluate with the private evaluator bundle.

Runner bundles must not contain gold labels. External baselines are scored on Track A shared outcomes and are not penalized for missing FireAgent-only routing or SAFE-Router internals. Track B remains an ours-only diagnostic track.

The seed curated split is synthetic/template-based/single-curator. Treat results as controlled evidence, not independent expert validation.
