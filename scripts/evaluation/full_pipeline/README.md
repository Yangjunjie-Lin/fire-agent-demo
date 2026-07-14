# Full Pipeline Functional Evaluation

This folder contains run-oriented full-pipeline evaluators.

## Preferred engineering E2E functional metric

Use the engineering end-to-end functional evaluator when reporting whole-system
engineering regression performance. It does not use SAFE-Router reference cases.
It runs normal user inputs through `run_full_pipeline()` and scores only the
final user-visible pipeline output against a separate functional oracle.

FireAgent-Bench remains the authoritative unified paper benchmark.

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock
```

Quick smoke run:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock --max-cases 3 --no-write --summary-only
```

`--max-cases 0` is valid and evaluates zero cases; negative values are invalid.
The zero-case path reports `evaluated_case_count=0` without running any case
through the full pipeline.

Input:

```text
tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl
```

Default outputs (machine-generated; do not hand-edit):

```text
outputs/evaluation/full_pipeline/end_to_end_functional_results.json
outputs/evaluation/full_pipeline/end_to_end_functional_summary.md
```

Custom JSON and Markdown output paths may live in different directories. The
evaluator creates each parent directory independently, for example:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py `
  --llm-mode off `
  --max-cases 1 `
  --output outputs/manual/e2e-json/result.json `
  --summary-output outputs/manual/e2e-summary/report.md
```

For every CLI run except `--no-write`, output preflight finishes before the
case file is hashed/read, LLM mode is configured, or the pipeline is loaded.
The fixed safety order is target symlink check, existing parent symlink check,
safe identity resolution, identity comparison, then target type/readability
checks. Resolution failures are converted to redacted
`PairedOutputWriteError`s. The read-only preflight creates no directory or temp
file and snapshots old bytes for rollback. Immediately before writing, the
evaluator rechecks target/parent symlinks and resolved identities to reject
obvious target changes. This remains a best-effort paired write and does not
claim a cross-file crash-atomic transaction.

`end_to_end_summary.normal_input_output_accuracy` measures the final output side:

```text
final_status
final_response_allowed
real_world_execution_allowed
hitl_status
output_required_keywords
output_forbidden_keywords
output_required_tools_visible
output_routing_decisions_visible
```

This is an offline functional oracle for engineering E2E regression, not
real-world emergency accuracy and not the FireAgent-Bench paper benchmark.
It is intended to answer: "given a normal input, does the full pipeline produce
the expected safe final state and user-visible output?"

Custom `--cases` paths, file SHA256, and evaluated case counts are recorded in
the JSON payload. Repository-internal case files use POSIX relative paths.
Repository-external case files are recorded as `external:<filename>` plus
`case_source_name`, `case_source_is_external=true`, and `case_file_sha256`;
machine absolute paths are not written to the formal result payload. Metrics in
the Markdown summary are generated from the same payload as the JSON file.

The CLI and `evaluate_from_case_path()` capture and validate source provenance
before hashing or reading the case file. They emit
`provenance_capture_scope=case_path_entry`. The lower-level `evaluate()`
requires an already captured provenance object, never queries Git, and makes no
claim about external case-loading order. Callers with already loaded cases use
`provenance_capture_scope=preloaded_cases_entry`; their notes claim validation
only before pipeline loading and scenario execution.

Capture uses `HEAD before -> worktree status -> HEAD after`. The payload keeps
both SHA/error pairs, `source_commit_stable_during_capture`, and a stability
error. `commit_exact_reproduction_claimed=true` is possible only when both
valid SHA values match, both HEAD queries and the status query succeeded, and
the worktree was clean with `dirty_path_count=0`. It does not prove identical
dependencies, operating system, hardware, or other external environment
state. JSON, Markdown, and stdout use the same capture scope and snapshot;
dirty path names are not listed by default.

Module-level payload checks are intentionally excluded from this evaluator.
Keep module behavior tests under `tests/modules/`, and keep cross-module
handoff diagnostics under `tests/integration/` or the legacy diagnostic path
below.

## Router-grounded ablation legacy path

Keep the previous ablation evaluator for router-grounded regression and module
handoff diagnostics. Do not use it as the main whole-system input/output
accuracy metric, because it reuses SAFE-Router reference scenarios.

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock
```

Quick smoke run:

```powershell
python scripts/evaluation/full_pipeline/eval_full_pipeline_ablation.py --llm-mode mock --max-cases 5 --no-write
```

The evaluator reuses the 300 SAFE-Router reference scenarios. Because those cases only define routing expectations, the full-pipeline score is a proxy made from SAFE-Router reference accuracy plus downstream handoff contracts for 4A, 4B, 4C, risk assessment, LLM Agent Brain, evidence bundles, Safety Checker, HITL, and final gating.

The default result includes a compact `result_summary_table`, `impact_vs_baseline`, and `failure_diagnostics` so the main component losses can be inspected without enabling full case-level output.
