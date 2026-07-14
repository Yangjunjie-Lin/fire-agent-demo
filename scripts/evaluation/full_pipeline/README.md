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

Before writing paired JSON/Markdown outputs, the evaluator verifies that the
two targets are different, that neither target is a symbolic link, that no
existing parent-path component is a symbolic-link directory, that any existing
target is a regular file, and that old target bytes can be read for best-effort
rollback. Symlink and other invalid targets fail closed before parent
directories or temp files are created. This remains a best-effort paired write
and does not claim a cross-file crash-atomic transaction.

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

The evaluator captures one source-provenance snapshot before reading cases,
configuring LLM mode, loading the pipeline, or executing any scenario. The E2E
payload records `source_commit_sha`, `source_commit_error`, the true run-start
`source_tree_clean_at_start`, `dirty_path_count`,
`worktree_provenance_error`, `provenance_captured_at`,
`provenance_capture_phase=before_evaluation`, and
`commit_exact_reproduction_claimed`. The exact claim is true only when the HEAD
query returned a valid 40-character lowercase Git SHA without error and the
run-start worktree query returned clean with `dirty_path_count=0` and no error.
It does not prove identical dependencies, operating system, hardware, or other
external environment state. Dirty or unknown engineering runs remain useful
for debugging and regression but cannot make the exact claim. The Markdown
summary and stdout JSON are generated from the same payload as the disk JSON,
and dirty path names are not listed by default.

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
