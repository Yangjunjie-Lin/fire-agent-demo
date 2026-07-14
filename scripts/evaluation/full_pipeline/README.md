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

This engineering evaluator supports only `off` and deterministic `mock` LLM
runtime modes. It rejects `api`. For both supported modes it temporarily sets
all API-key environment variables to the empty string (it does not delete
them), sets `FIRE_AGENT_E2E_NETWORK_LLM_DISABLED=1`, and later restores each
caller's exact prior state, including missing and already-empty values. Keeping
the variables present blocks `load_dotenv(..., override=False)` from
reinjecting a `.env` key during first import. The LLM config loader and
`SiliconFlowLLMClient` constructor also enforce the runtime guard as
defense-in-depth. The selected mode is still passed explicitly as
`input_llm_mode` and `agent_llm_mode`.

These `os.environ` mutations are process-wide, so public evaluator runtimes are
serialized by a module-level `threading.RLock` that covers the full lifecycle:
API-key blanking, runtime guard, pipeline execution, runtime isolation audit,
scoring, and environment restore. Multiple threads calling public evaluators
therefore run serially in the same process; one thread cannot restore keys or
clear the guard while another still holds the isolated environment. The lock
is reentrant for same-thread nesting. It is not a Pipeline-wide thread-safety
guarantee, not a claim that all project globals are thread-safe, and not a
cross-process or distributed lock—distinct processes have independent
environments. Engineering E2E does not promise parallel throughput in-process;
isolation safety ranks above concurrent execution.

Every completed case is audited after `run_full_pipeline()` and before
scoring. The audit checks semantic-adapter call flags, requested/effective
input mode, nested interpreter provider, and Agent Brain runtime
mode/status/provider/model. Any API/network trace raises
`EvaluationRuntimeIsolationError` before scoring, later cases, or successful
output writing. Successful top-level `paid_api_used=false` and
`network_llm_call_attempted=false` values are aggregations of those per-case
audits, not unconditional declarations. Agent Brain mock does not read real
API configuration, construct `SiliconFlowLLMClient`, or make a network
request; environment keys cannot upgrade mock to API mode.

Quick smoke run:

```powershell
python scripts/evaluation/full_pipeline/eval_end_to_end_functional.py --llm-mode mock --max-cases 3 --no-write --summary-only
```

`--max-cases 0` is valid and evaluates zero cases; negative values are invalid.
The zero-case path still reads and validates the complete case file once, binds
its SHA256 and byte size, and reports the full `source_case_count`, while
`evaluated_case_count=0` prevents any case from entering the pipeline.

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

The two resolved output targets must be different files and neither target may
be an ancestor of the other. Every existing parent component must be a real
directory, not a regular file or symbolic link. Topology and parent-component
failures are rejected during the read-only CLI preflight, before case loading,
LLM configuration, pipeline loading, directory creation, or temp writes.

For every CLI run except `--no-write`, output preflight finishes before the
case file is hashed/read, LLM mode is configured, or the pipeline is loaded.
The fixed safety order is target symlink check, existing parent symlink check,
safe identity resolution, identity comparison, then target type/readability
checks. Resolution failures are converted to redacted
`PairedOutputWriteError`s. The read-only preflight creates no directory or temp
file and snapshots each target's existence, bytes, SHA256, and size for stale
snapshot detection and rollback. The writer checks symlinks, resolved identity,
existence, type, and bytes before parent creation, after both temp writes, and
between the JSON and Markdown replacements. Rollback restores a prior snapshot
only while the target still contains this writer's exact bytes; a later
concurrent update is preserved and reported as an incomplete rollback. This
remains a best-effort paired write and does not claim a cross-file crash-atomic
transaction.

The metric contract is fixed at
`metric_contract_version=engineering_e2e_output_v2`.
`end_to_end_summary.normal_input_output_accuracy` is retained as a
compatibility alias for `case_macro_accuracy`: both are the macro average of
each case's applicable-check accuracy. `applicable_check_micro_accuracy`
divides all passed applicable checks by all applicable checks across cases and
is `null` when that denominator is zero. N/A checks enter neither its
numerator nor denominator. The scored output checks are:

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

Custom `--cases` paths, file SHA256, byte size, source case count, and evaluated
case count are recorded in the JSON payload. A single `read_bytes()` supplies
the SHA256, UTF-8 decoding, JSONL parsing, byte size, and source count; only
after full validation does `max_cases` truncate the evaluated cases.
Repository-internal case files use POSIX relative paths.
Repository-external case files are recorded as `external:<filename>` plus
`case_source_name`, `case_source_is_external=true`, and `case_file_sha256`;
machine absolute paths are not written to the formal result payload. Metrics in
the Markdown summary are generated from the same payload as the JSON file.

Case-path evaluation records
`case_source_binding_scope=single_read_case_bundle` and
`case_source_bytes_bound=true`: SHA256, byte size, JSONL parsing, validation,
and source count derive from the same raw-byte read. Only the private
sealed loader bundle can produce this scope. Its immutable raw bytes are the
fact source: SHA256 and size are rechecked and evaluation reparses cases from
those same bytes without rereading disk. It has no mutable `cases` fact source,
and a caller-forged or unsealed bundle is rejected. Public
`evaluate_preloaded_cases()` and the compatibility-only `evaluate()` alias
always record `case_source_binding_scope=caller_supplied_preloaded_cases` and
`case_source_bytes_bound=false`; callers cannot override either field, even
when they provide SHA/size metadata. File and preloaded entries share one case
validator for field types, normalized unique `case_id` values, and the oracle contract. The
complete supplied list is validated before any `max_cases` truncation.
For preloaded entries, `source_case_count` is fixed to the complete validated
list length; neither public function accepts a caller count override, and
`max_cases` changes only `evaluated_case_count`.

The engineering E2E oracle has an independent minimum strict contract; it is
not the complete FireAgent-Bench schema. All eight fields actually consumed by
scoring must exist with strict string, boolean, or list-of-non-empty-string
types. `expected_real_world_execution_allowed` must be false. Malformed or
incomplete oracles fail before pipeline loading. Empty Oracle lists are valid
and mean that the corresponding list check is not applicable: it records
`applicable=false`, `passed=null`, and an N/A reason. N/A checks enter neither
the score numerator nor denominator, do not cause strict-pass failure, and do
not enter failure diagnostics; a check that is N/A for every case has summary
accuracy `null`. Thus an empty list cannot gain score through `all([])`.
`required_output_keywords` and `forbidden_output_keywords` must also have
no identical trim-normalized token; exact overlap fails before pipeline
loading. Satisfiability also follows the actual case-sensitive substring
scorer (`required_token in display_text` and
`forbidden_token not in display_text`): if a forbidden token is a substring
of a required token, any matching required text necessarily matches the
forbidden token, so the Oracle is rejected before pipeline loading. The
reverse relationship is not automatically contradictory—a required token that
is a substring of a forbidden token can still admit a legal display text.

The v2 contract introduced applicable/N/A semantics, variable per-case
denominators, and separate case-macro and applicable-check-micro aggregates.
Older v1-style engineering results put all eight checks in the denominator and
could award vacuous passes to empty lists. They are not directly comparable
with v2 results and must be rerun with the current evaluator. This versioning
does not change FireAgent-Bench labels, weights, or paper artifacts.

The CLI and `evaluate_from_case_path()` capture and validate source provenance
before hashing or reading the case file. They emit
`provenance_capture_scope=case_path_entry` and reject any other scope. The
preloaded `evaluate_preloaded_cases()` and compatibility `evaluate()` entries
require `provenance_capture_scope=preloaded_cases_entry` and reject
`case_path_entry` rather than rewriting it. They never query Git and claim
validation only before pipeline loading and scenario execution, not before an
external caller loaded the cases.

Capture uses `HEAD before -> worktree status -> HEAD after`. The payload keeps
both SHA/error pairs, `source_commit_stable_during_capture`, and a stability
error. `commit_exact_reproduction_claimed=true` is possible only when both
valid SHA values match, both HEAD queries and the status query succeeded, and
the Git-visible worktree was clean with `git_status_entry_count=0`.
`dirty_path_count` remains a compatibility field equal to the number of non-empty
`git status --porcelain` entries; neither field promises a count of underlying
files. The fixed `commit_exact_reproduction_scope` is
`git_visible_repository_state`. The exact claim excludes ignored files,
dependency installations, environment variables, databases, caches, external
APIs/services, system configuration, operating system, hardware, and concurrent
external processes. JSON, Markdown, and stdout use the same capture scope and
snapshot; dirty entry names are not listed by default.

Paired-output identity uses resolved, `normpath`/`normcase`-normalized keys,
component-wise ancestor checks, and `samefile` for existing targets. On a
case-insensitive Windows filesystem, `Result.json` and `result.json` are the
same target. Ubuntu CI retains compileall, focused Freeze/E2E tests, and the
full suite; Windows CI runs focused E2E/path compilation and tests only.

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
