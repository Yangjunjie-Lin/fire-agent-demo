# Reproducibility

## Canonical scenario runner (research entry)

`scripts/run_scenario.py` runs only `full_system` and true causal re-execution methods. Diagnostic baselines use `compare_methods.py`. Persistence is always false. `--evaluate` requires `--dataset` or `--case-file` (canonical `validate_case`); no `--gold` flag — cases carry Gold.

Scenario inference:

```bash
python scripts/run_scenario.py \
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" \
  --full
```

Benchmark evaluation:

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

Baseline / diagnostic:

```bash
python scripts/evaluation/fireagent_bench/compare_methods.py \
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl \
  --agent-brain-mode llm_mock
```

## Freeze preflight

Requires a clean working tree. If the branch is behind `main`, preflight reports `formal_freeze_allowed: false` (`reason: branch_behind_main`). If the branch sync state cannot be determined (`behind_main=null`), Formal preflight also fails closed (`reason: branch_sync_status_unknown`); unknown is never treated as `behind_main=0`. Engineering tests may still run; formal freeze must not proceed until the branch is synced.

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start
```

## Formal freeze

Formal freeze requires a **clean committed HEAD** that is **not behind `main`**, then dual staging + deterministic verify + transactional publish:

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

### Contract closure notes

- Resource experiments record `pre_execution_effective_contract_passed`, `post_execution_integrity_passed`, and `effective_experiment_contract_passed` separately in `experiment_manifest.json`.
- When `resource_experiment_required=true`, freeze validators require `effective_experiment_contract_passed=true` in addition to manifest validation.
- Publish may return `passed_with_cleanup_warning` or `passed_with_lock_warning`; these are **not** full freeze success (`failed_cleanup` / `failed_lock_cleanup` / `failed_status_consistency`).
- Performance integrity in resource experiments uses real `validate_performance_integrity()` output, not resource-mutation inference.
- Formal eligibility uses one formula; `formal_eligible` and `experiment_formal_eligible` must match.
- Committed `test_status.md` may be stale for the current HEAD; use engineering evidence under `outputs/manual/` (including `final_serialized_freeze_closure_test_status.json`) until a clean formal freeze regenerates formal test status.
- `paper_artifact_manifest.json` records artifact validation only; overall freeze completion is in `freeze_run_status.json` + `freeze_completion_receipt.json`.
- Freeze Completion Receipt binds the exact byte-level SHA-256 values of Artifact Manifest, Publish Status, Freeze Run Status, and the final Consistency Report. Any post-receipt modification to a bound status file invalidates the receipt. Formal Freeze success requires both disk consistency validation and receipt validation.
- Receipt validation failure deletes the invalid receipt, writes `freeze_completion_receipt_validation.json`, rewrites final freeze status to `failed_receipt_validation`, reruns disk consistency validation, and returns non-zero while preserving `publish_status=passed`. Auxiliary failures (invalid receipt deletion or validation report write) do not block the core failure rewrite.
- All four Receipt bound files must reference canonical paths: Artifact Manifest to the expected formal file, and Publish Status / Freeze Run Status / Consistency Report to the fixed filenames under the current `run_root`. All four bound files must carry non-empty transaction IDs matching the Receipt.
- Consistency status-file loading fails closed on invalid UTF-8 without raising unhandled `UnicodeDecodeError`. Receipt `schema_valid` covers full header and binding structure with strict string/time validation for `source_commit_sha`, `generated_at`, and `created_at`. Formal Artifact Manifest must carry explicit non-empty `publish_transaction_id`; plain `transaction_id` cannot substitute. Binding schema strictly validates all flat/bound path and SHA fields. Receipt failure-path auxiliary errors, failure reasons, and `formal_receipt_evidence_complete` are persisted into the final disk Consistency Report on failure paths only. Once the Completion Receipt is written, its four bound files (including the Consistency Report) are immutable; the Validation Report holds post-receipt evidence separately. `freeze_completion_receipt_validation.json` binds the Receipt's raw-byte SHA-256, transaction ID, source commit, and canonical relative path; failure paths capture a pre-deletion snapshot. Formal success writes an initial Validation Report and then a disk `final_candidate` Validation Report (`evidence_closure_phase=final_candidate`). The disk candidate records receipt-side facts (`initial_evidence_bundle_valid`, `final_receipt_revalidation_passed`, `final_receipt_sha_bindings_passed`, `final_bundle_revalidation_required`, `receipt_evidence_candidate_complete`) and must not self-certify `final_bundle_revalidation_passed=true` or `formal_eligible=true`. Successful Validation Reports must have `errors=[]`; reports with `validation_passed=true` and non-empty errors are rejected. The independent Evidence Bundle Validator derives `evidence_bundle_valid`, `receipt_evidence_complete`, `formal_receipt_evidence_complete`, and `formal_eligible` from current disk contents. `evidence_bundle_valid` means the receipt evidence chain is technically complete; `formal_eligible` additionally requires formal execution class, clean start, `behind_main=0`, and completed final receipt/bundle revalidation. Engineering runs may have `receipt_evidence_complete=true` while `formal_eligible=false`; `behind_main=null` also keeps Formal eligibility false. Formal Freeze success requires disk Consistency, Receipt Validator, Validation Report persistence, Evidence Bundle validation, and a final disk revalidation of Receipt and Bundle without rewriting bound files or the Validation Report afterward.
- `transactional_publish_batch()` and `transactional_publish_one()` both return the full transaction-level Publish Report. `transactional_publish_one()` additionally exposes the single item through `item` / `items` without dropping lock, cleanup, rollback, or transaction metadata, and forwards `transaction_id` and `lock_path`.
- Only committed publish states require Paper Manifest to carry the current transaction ID; uncommitted/rolled-back paths require publish/freeze ID match only.
- All committed publish states enforce full committed-transaction semantics (completed publish, formal tree modified, post-publish validation passed, no rollback flags).
- Final disk Consistency Validation rejects `not_started` publish and `pending` freeze/completion outcomes; only the first provisional `passed`/`pending` check is allowed before finalization.
- `failed_preflight`, `lock_conflict`, `preparation_failed`, and `rolled_back` each have complete boolean and exit-code contracts.
- Warning publish states must immediately map to explicit failed freeze states (`failed_cleanup`, `failed_lock_cleanup`, `failed_post_commit_cleanup`); cleanup-only warnings must prove lock was released.
- `publish_status.json` and `freeze_run_status.json` strictly mirror publish, rollback, backup cleanup, and lock fields (including `publish_attempted`, `backup_paths_removed`, `lock_release_error`).
- Publisher rollback/temp cleanup and lock release exceptions are converted to structured publish reports and must not escape as orchestration `preparation_failed`.
- `item.rolled_back` is set only after per-item restore and residue cleanup succeed; destination validation is computed independently per mapping.
- Publish / freeze / completion statuses use explicit enumerations; unknown or misspelled values fail validation.
- Successful rollback deletes current-transaction temp, backup, and `.publish_failed_<transaction_id>` residue after restoring destinations.
- `rollback_failed` conservatively sets `formal_artifacts_modified=true`.
- All publish reports, including orchestration exception fallbacks, use the unified full-field contract (`build_publish_report()`).
- Existing but invalid Paper Manifest fails consistency validation even after uncommitted/rolled-back publish.
- Status file load reports use `payload_present`; `paper_manifest_present` / `paper_manifest_valid` are outer Paper-only fields.
- `publish_status.json` is authoritative for publish fields; freeze mirrors must match exactly (no `or` merge).
- Missing/corrupt status JSON returns structured validation failure; `formal_execution_count=0` is valid.

This regenerates seed_curated mock predictions/metrics, supplemental tables, paper-style report, interop bundles, and module-track reports under staging first. It does **not** call paid LLM APIs. Mock/smoke outputs stay isolated (`formal_result=false`).

### Batch transactional publish

Formal freeze uses **multi-destination batch transactional publish**, not per-mapping best-effort swaps. All required sources are verified in preflight; all temps are validated before any formal tree is modified; any swap or post-publish validation failure rolls back **the entire batch** and removes transaction-owned residue on successful rollback. Single-target atomic replace is not equivalent to whole-freeze atomic publish. `freeze_run_status.json` records real publish/rollback fields (`publish_attempted`, `publish_status`, `formal_artifacts_modified`) — never inferred from `execution_class` alone; `rollback_failed` always marks the formal tree as modified.

### Resource ablation effective manifest

Resource ablation writes parent + effective resource identity. Effective SHA binds parent bundle SHA, parent bundle config SHA, ablation id, normalized disabled resources, effective rule/evidence/triple id sets, and dynamic-state suppression. Resource `formal_resource_eligible` is separate from experiment formal eligibility; pure deletion ablation from an approved-only parent does not automatically forfeit resource formal eligibility, but may fail a specific experiment layer contract.

Canonical freeze entry only: `scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py` (do not document the removed root wrapper as the main entry).

## Offline mock reproduction (without formal freeze gates)

```powershell
$env:PYTHONPATH="src"
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
```

Without `--require-clean-start`, this is an engineering regeneration path — it must not be treated as a passed formal freeze.

## Engineering E2E provenance and paired outputs

The engineering E2E evaluator accepts only `off` and deterministic `mock`; it
rejects `api`. Every public entry temporarily blanks (rather than deletes)
the caller's LLM API-key variables, sets
`FIRE_AGENT_E2E_NETWORK_LLM_DISABLED=1`, and restores the exact prior
missing/empty/non-empty state on exit. Present empty variables prevent
`load_dotenv(..., override=False)` from reinjecting `.env` keys during a
first import. The generic config loader and `OpenAICompatibleChatClient`
constructor also enforce the guard as defense-in-depth, while the selected mode remains
explicitly passed to input normalization and Agent Brain.

Because those environment mutations are process-wide, all public evaluator
LLM runtimes are serialized by a module-level `threading.RLock` covering the
full lifecycle (configure, pipeline evaluation, runtime isolation audit,
scoring, and restore). Concurrent threads in the same process therefore
cannot interleave restore of API keys or the runtime guard while another
evaluator still holds isolation. Same-thread nesting is reentrant. This is
only in-process serialization of engineering E2E LLM runtime environment
isolation; it is not a Pipeline-wide thread-safety guarantee, not a claim
that all project globals are thread-safe, and not a cross-process or
distributed lock. Isolation safety ranks above in-process parallel
throughput.

After every pipeline run and before scoring, a fail-closed runtime audit checks
semantic input call flags/modes/provider and Agent Brain
mode/status/provider/model. It rejects API/network traces before scoring,
later cases, or successful output writes. Successful
`paid_api_used=false` and `network_llm_call_attempted=false` fields are
aggregated from the per-case audits; they are not unconditional declarations.
Mock reads no real API configuration, constructs no real client, and makes no
network request.

The CLI and `evaluate_from_case_path()` capture and validate source provenance
before hashing or reading the case file, configuring LLM mode, loading the
pipeline, or executing a scenario. These case-path entries emit
`provenance_capture_scope=case_path_entry` and reject the preloaded scope.
`evaluate_preloaded_cases()` and compatibility `evaluate()` require supplied
`provenance_capture_scope=preloaded_cases_entry` and reject `case_path_entry`
rather than silently rewriting it. They do not query Git or claim capture
preceded case loading performed by an external caller. JSON, Markdown, and
stdout carry the same scope and snapshot.

Provenance capture uses `HEAD before -> worktree status -> HEAD after` and
records both SHA/error pairs plus `source_commit_stable_during_capture` and a
stability error. `commit_exact_reproduction_claimed=true` is possible only
when both SHA values are valid and identical, both HEAD queries and the status
query succeeded, and the run-start worktree is clean with
`git_status_entry_count=0`. The compatibility field `dirty_path_count` is equal
to the number of non-empty `git status --porcelain` entries; it is not a strict
count of underlying files. A changed or unknown HEAD fails the exact claim
without preventing an engineering evaluation. The fixed exact reproduction
scope is `git_visible_repository_state`: it covers only the stable HEAD and
Git-visible clean worktree captured at run start. It excludes ignored files,
installed dependencies, environment variables, databases, caches, external
APIs/services, system configuration, operating system, hardware, and concurrent
external processes.

The case-path evaluator calls `read_bytes()` once. SHA256, byte size, UTF-8
decoding, JSONL parsing, validation, and `source_case_count` all derive from
those same bytes. `max_cases` truncation happens only after full validation;
therefore `max_cases=0` still binds and validates the complete source.
This mode records `case_source_binding_scope=single_read_case_bundle` and
`case_source_bytes_bound=true`. Only the private sealed loader bundle can
produce that structural claim. Immutable raw bytes are its fact source; SHA256
and size are rechecked and cases are reparsed from those bytes for evaluation,
without rereading disk. The bundle exposes no mutable `cases` fact source, and
forged or unsealed bundles are rejected. Public `evaluate_preloaded_cases()` and the
compatibility-only `evaluate()` alias always record
`caller_supplied_preloaded_cases` with `case_source_bytes_bound=false`; callers
cannot override these values, even when they provide SHA/size metadata. File
and preloaded entries share the same field, oracle, normalization, and
duplicate-`case_id` validator, applied to the complete supplied source before
`max_cases` truncation.
For a preloaded entry, `source_case_count` is exactly the complete validated
list length. The public APIs accept no count override, and `max_cases` changes
only `evaluated_case_count`.

The engineering E2E oracle has an independent minimum strict contract, not the
complete FireAgent-Bench schema. All eight fields consumed by scoring are
required and must have their exact non-empty-string, boolean, or
list-of-non-empty-string types. List values are unique after trimming, and
`expected_real_world_execution_allowed` must be false. Malformed or incomplete
oracles fail before pipeline loading. An empty Oracle list means its list check
is not applicable and records `applicable=false`, `passed=null`, plus an N/A
reason. N/A checks are omitted from the score numerator and denominator,
strict-pass failures, and failure diagnostics. Summary accuracy is `null` when
a check has zero applicable cases. Empty lists therefore cannot gain credit
through `all([])`; scalar checks remain always applicable.
`required_output_keywords` and `forbidden_output_keywords` may not contain
the same trim-normalized, case-sensitive token; a conflict fails before
pipeline loading for file and preloaded entries. Oracle satisfiability also
matches the substring scorer: when a forbidden keyword is a substring of a
required keyword, the Oracle is necessarily unsatisfiable and fails closed
before the pipeline. The reverse relationship is not auto-rejected—a required
token that is a substring of a forbidden token can still admit legal output.

The engineering metric contract is
`engineering_e2e_output_v2`. `normal_input_output_accuracy` remains a
compatibility alias equal to `case_macro_accuracy`, the macro average of
case-level applicable-check accuracy. `applicable_check_micro_accuracy` is
the aggregate passed/applicable check ratio and is `null` for a zero
denominator; N/A checks enter neither numerator nor denominator. The v2
contract introduced applicability/N/A semantics and separate macro/micro
aggregates. Older v1-style results used all eight checks as the denominator
and could give empty lists vacuous credit, so old and v2 engineering results
are not directly comparable. Old results must be rerun with current code.
This contract does not modify formal FireAgent-Bench labels or weights.

Except with `--no-write`, CLI output preflight completes before case loading,
LLM configuration, and pipeline loading. The safety order is target symlink,
existing parent symlink, redacted safe resolve, identity comparison, then
type/readability checks. Preflight is read-only: it creates no directory or
temp file and snapshots existence, bytes, SHA256, and size. The writer also
checks existence and content freshness before parent creation, after temp
writes, and between the two replacements. Rollback restores an old JSON
snapshot only when the current target still equals this writer's bytes; a
concurrent update is preserved and reported as an incomplete rollback. This is
still a best-effort paired write and does not claim a cross-file crash-atomic
transaction.

Resolved JSON and Markdown output targets use `normpath`/`normcase` identity
keys, component-wise ancestor checks, and `samefile` checks for existing
targets. They must be different and must not form an ancestor/descendant pair;
on a case-insensitive Windows filesystem, `Result.json` and `result.json` are
the same target. Identity keys are checked again before writing. Every existing
parent component must be a real directory and must not be a symbolic link.
These checks complete before case loading or output-side directory/temp
creation. Ubuntu CI retains compileall, focused Freeze/E2E tests, and full
pytest; Windows CI runs focused E2E/path compilation and tests only.

## Manifest binding

Each formal reproduction writes:

`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`

Fields: commit SHA, dataset SHA, corpus SHA, config SHA, model, method, seed, timestamp, environment, schema version, freeze status.

## Gold isolation

- Runner Bundle (`artifacts/firebench_interop_v1/runner_*`) contains inputs only — no gold.
- Evaluator Bundle contains gold separately.
- Prediction generation must not read gold labels.
- Canonical `run_scenario.py --evaluate` scores from Gold embedded in validated benchmark cases, not from a separate `--gold` file.

## Real LLM experiments (manual; do not auto-run)

```powershell
$env:PYTHONPATH="src"
# Requires user-provided API keys and explicit budget approval.
python scripts/evaluation/fireagent_bench/run_fireagent_bench.py `
  --cases benchmarks/fireagent_bench_v1/cases/seed_curated.jsonl `
  --method full_system `
  --agent-brain-mode llm_api `
  --output outputs/fireagent_bench_v1/seed_curated/full_system_api_predictions.json
```

Do not tune on private test. Do not promote mock scores into paper tables.

## Split naming

| Name | Meaning |
|---|---|
| seed_curated | synthetic/template-based, single-curator development seed |
| legacy_internal_aggregate | formerly called external_holdout (legacy path name); internal aggregate, not external generalization |
| SAFE-Router 300-case set | development/regression only |
| future: dev / validation / test_public / test_private / expert_adjudicated / adversarial / temporal_dynamic | planned formal splits |
