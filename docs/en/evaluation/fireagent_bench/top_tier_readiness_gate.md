# Top-tier Readiness Gate

This gate records honest readiness for FireAgent-Bench / firebench-interop-v1.
Items are `true` only when code, tests, and docs agree. Mock scores are not paper leaderboard evidence.
Do not invent paper readiness: `paper_ready` stays `false` until expert labels, private test lock, real-model runs, and external baselines exist.

**Scope:** This project does not train or fine-tune foundation language models. LLM APIs are constrained inference components only. Optimization focuses on resource enrichment, system weight and threshold calibration, ablation, and benchmark-driven evaluation.

`real_model_ready` means real API or local **inference** experiments are ready — not model training.

## Engineering readiness flags (honest)

After Formal Experiment Correctness Closure, the following **engineering infra** flags are `true` (code + tests + docs aligned). Research / paper claims stay false or partial.

| Flag | Status |
|---|---|
| engineering_ready | true |
| system_architecture_frozen | true |
| canonical_scenario_entrypoint_ready | true (`scripts/run_scenario.py`: full_system + true causal re-execution only; persist always false; `--evaluate` on canonical cases only; `--resource-config` / `--runtime-config`) |
| gold_scored_evaluation_ready | true (dataset IS canonical cases; no `--gold` flag) |
| llm_api_inference_ready | true (OpenAI client + `off`/`mock`/`api` modes; no paid calls by default) |
| llm_finetuning_required | false |
| resource_bundle_configuration_ready | true |
| resource_injection_ready | true |
| resource_versioning_ready | true |
| runtime_parameter_configuration_ready | true |
| dynamic_state_validation_ready | true |
| warmup_protocol_ready | true (warmup **copies** cases; does not shrink formal dataset) |
| repetition_identity_ready | true (`execution_id` for repetitions / resume) |
| resource_ablation_fingerprint_ready | true (parent + **effective** resource SHA) |
| full_module_latency_ready | true |
| large_scale_batch_runner_ready | true |
| sharding_ready | true |
| resume_ready | true |
| formal_mode_gate_ready | true (blocks before warmup/cases; development stays `formal_eligible=false`) |
| resume_integrity_ready | true (missing formal predictions reject resume) |
| engineering_freeze_isolated | true (`outputs/freeze_engineering/`; no formal paper writes) |
| large_scale_readiness_checker_ready | true (`check_large_scale_readiness.py`) |
| large_scale_smoke_protocol_ready | true (`run_large_scale_readiness_smoke.py`) |
| real_latency_measurement_ready | true |
| throughput_measurement_ready | true (formal vs total wall clocks separated; warmup excluded from formal throughput) |
| resource_ablation_ready | implementation complete; awaiting clean-HEAD formal validation |
| resource_comparison_ready | true |
| freeze_resource_validation_ready | true (validators exist; see `resource_experiment_required` note below) |
| benchmark_driven_optimization_ready | true |
| resource_enrichment_ready | partial (infra ready; formal reviewed corpora still expanding) |
| artifact_freeze_code_ready | implementation complete; awaiting clean-HEAD formal validation |
| dataset_pipeline_ready | true |
| annotation_tools_ready | true |
| statistics_tools_ready | true |

### Still false / honest (not engineering-infra closure)

| Flag | Status |
|---|---|
| formal_reviewed_resource_ready | false (`formal_reviewed_v1` is approved-only and may fail until corpora are reviewed) |
| ready_for_development_large_scale | true when readiness checker + engineering smokes pass on current HEAD |
| ready_for_formal_large_scale | false until reviewed resources + clean/not-behind-main + formal gate pass |
| parameter_calibration_ready | false (research calibration of weights/thresholds still open) |
| expert_evaluation_ready | false |
| external_baseline_ready | partial |
| real_model_ready | false |
| artifact_freeze_executed_on_clean_head | false until formal freeze on clean committed HEAD not behind `main` |
| paper_ready | false |

`configs/experiments/paper_v1.yaml` sets `resource_experiment_required: false` — formal resource paper claims are **not** frozen yet. Committed `test_status` may refer to an earlier formal run; re-validate on a clean HEAD.

Mock `mock_offline` runs are isolated under `outputs/interop/<split>/smoke/` and always set `formal_result=false`.
Overall score is secondary; safety-critical metrics are reported separately.

### Test status staleness (contract closure)

Committed `artifacts/fireagent_bench_v1/paper/reports/test_status.md` still references HEAD `0eb570a` — **historical / stale for current HEAD** (`119a560`+). Do not treat it as evidence for uncommitted contract-closure changes. Regenerate only after sync main → commit → clean tree → full pytest → deterministic formal freeze.

Engineering evidence for contract closure: `outputs/manual/final_contract_closure_test_status.json`.
Engineering evidence for gate closure: `outputs/manual/final_gate_closure_test_status.json`.
Engineering evidence for formal-readiness bug closure: `outputs/manual/final_formal_readiness_test_status.json`.
Engineering evidence for serialized-freeze closure: `outputs/manual/final_serialized_freeze_closure_test_status.json`.
Engineering evidence for rollback consistency closure: `outputs/manual/final_rollback_consistency_closure_test_status.json`.
Engineering evidence for publish state machine closure: `outputs/manual/final_publish_state_machine_closure_test_status.json`.
Engineering evidence for failure-state closure: `outputs/manual/final_failure_state_closure_test_status.json`.
Engineering evidence for receipt integrity and single-publish API closure: `outputs/manual/final_receipt_and_single_publish_closure_test_status.json`.
Engineering evidence for receipt failure-closure and portable validation: `outputs/manual/final_receipt_failure_closure_test_status.json`.
Engineering evidence for receipt failure-safe closure and canonical binding: `outputs/manual/final_receipt_failure_safe_closure_test_status.json`.
Engineering evidence for receipt schema strictness and Formal validation-report persistence: `outputs/manual/final_receipt_schema_closure_test_status.json`.
Engineering evidence for receipt evidence persistence and validation-report binding: `outputs/manual/final_receipt_evidence_binding_test_status.json`.
Engineering evidence for immutable Receipt closure and Evidence Bundle correctness: `outputs/manual/final_immutable_receipt_closure_test_status.json`.

### Serialized freeze state model

| File | Responsibility |
|---|---|
| `paper_artifact_manifest.json` | Artifact content, inputs, validator evidence, checksums, `artifact_validation_status` — not overall freeze completion |
| `publish_status.json` | Transactional publish state (`transaction_id`, rollback, cleanup, lock) |
| `freeze_run_status.json` | Overall freeze final conclusion (`freeze_status`, `freeze_completion_status`, `exit_code`) |
| `freeze_completion_receipt.json` | Written only after final on-disk consistency validation passes; binds SHA-256 of Artifact Manifest, Publish Status, Freeze Run Status, and final Consistency Report; validated before Formal Freeze may succeed |
| `freeze_completion_receipt_validation.json` | Initial then `final_candidate` receipt validation facts; the disk report must not self-certify final bundle validation or `formal_eligible=true`; successful reports require `errors=[]` |

Status Consistency Validator reads serialized disk files (`validated_from_disk=true`); orchestration pre-assigns `publish_transaction_id` before publish. The Consistency Report is the final pre-receipt disk consistency evidence; the Validation Report is the post-receipt evidence chain — they must not circularly rewrite each other. Once the Completion Receipt is written, its four bound files are immutable. Formal Freeze success requires Consistency validation, Receipt validation, Validation Report persistence, Evidence Bundle validation, and final disk revalidation without any subsequent bound-file or Validation Report writes. Evidence Bundle technical validity is separate from Formal eligibility: the independent Evidence Bundle Validator derives `receipt_evidence_complete`, `formal_receipt_evidence_complete`, and `formal_eligible`; `behind_main=null` or any non-zero behind count keeps Formal eligibility false. Receipt failure paths capture a pre-deletion Receipt snapshot (SHA, transaction ID, source commit) before invalidating the Receipt. `transactional_publish_batch()` and `transactional_publish_one()` return the full transaction-level Publish Report; `transactional_publish_one()` adds an `item` convenience alias and forwards `transaction_id` / `lock_path`. Only **committed** publish states require Paper Manifest to carry the current transaction ID; uncommitted/rolled-back paths require publish/freeze ID match only (Paper may retain a prior transaction). All committed publish states enforce full committed-transaction semantics. Final disk validation rejects `not_started`/`pending` outcomes except the single provisional `passed`/`pending` first pass. Uncommitted and rolled-back publish states have explicit boolean/exit-code contracts. Warning publish states cannot remain `pending`. Cleanup-only warnings require `lock_released=true` and backup cleanup mirror fields. Publish/freeze mirror fields include rollback, backup cleanup, and lock metadata. Publisher internal exceptions are contained in structured publish reports. Per-item rollback and per-mapping destination validation are audited independently. Publish / freeze / completion statuses use explicit enumerations; unknown or misspelled values fail closed. Successful rollback restores formal destinations and deletes the current transaction's temp, backup, and `.publish_failed_<transaction_id>` residue. `rollback_failed` conservatively marks `formal_artifacts_modified=true`. All publish reports — including orchestration exception fallbacks — use the unified full-field contract via `build_publish_report()`. If a formal Paper Manifest file exists but is invalid JSON/object, consistency validation fails even after uncommitted or rolled-back publish. Status file load reports use `payload_present`; `paper_manifest_present` / `paper_manifest_valid` are outer Paper-only fields. Mirrored fields are compared strictly between `publish_status.json` and `freeze_run_status.json` without `or`-aggregation. Missing or invalid status JSON returns structured validation failure. `formal_execution_count=0` is preserved as a valid value.

| Gate | Status | Evidence | Blocker |
|---|---|---|---|
| architecture_ready | partial | Route-first + risk single-source + `fire_agent_demo.pipeline` | Legacy `run_behavior_demo(execute_modules=True)` compat wrapper remains |
| module_evaluation_ready | partial | Module tracks + causal call_count=0 for disableable layers | Expert gold sparse; benefit vectors incomplete |
| interop_ready | partial | Whitelist runner bundles regenerated; formal metadata + method run manifest | External baseline predictions awaiting; shared-corpus license pending |
| benchmark_ready | partial | seed/public contracts + exporter purity + error-analysis null-aware strict | synthetic/single-curator; legacy_internal_aggregate ≠ external generalization |
| real_experiment_ready | false | API path exists | Paid keys/budget not approved |
| expert_evaluation_ready | false | Annotation protocol | No independent multi-annotator IAA |
| paper_ready | false | Result registry + paper report builders | Needs clean-at-start formal freeze, expert labels, private test, external baselines, stats |

## Formal freeze command

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

If behind `main`: `preflight: blocked`, `reason: branch_behind_main`, `formal_freeze_allowed: false`. If sync status is unknown (`behind_main=null`): `reason: branch_sync_status_unknown` and Formal Freeze remains blocked.

## Hard constraints

- `real_world_execution_allowed` is always `false`
- Canonical scenario runner: persist always false; no `--no-persist` / `--allow-runtime-write`
- `run_scenario.py` does not run diagnostic baselines; use `compare_methods.py`
- `--evaluate` only with `--dataset` / `--case-file` (`validate_case`); no `--gold`
- mock results must not enter final paper leaderboards
- diagnostic_trace_intervention ≠ causal_reexecution
- Runner bundles must not leak category/severity/track/source metadata
- Formal Track A predictions must not invent IDs or decision semantics
- Controlled and native-system comparisons must not be mixed
- Shared corpus redistribution requires verified license evidence
- Exporter must not invent citations/supports/blocked actions/final status
- Risk Assessment is a single pipeline data source (Agent Brain must not recompute)
- Numeric `0.0` must not be treated as missing via `or` fallbacks
- Formal freeze requires clean committed HEAD not behind `main`
- No foundation-model SFT / QLoRA / PEFT training in project scope
- Formal freeze must bind `resource_bundle_sha256` (and effective SHA under ablation), `runtime_config_sha256`, `dataset_sha256`
- Warmup copies cases and must not shrink the formal scoring set
- Repetitions must use distinct `execution_id` values
- `formal_reviewed_v1` must not silently accept unreviewed assets

## Next user-owned steps

1. Sync branch with `main` if behind, commit clean HEAD, run formal freeze
2. Review / approve resource corpora so `formal_reviewed_v1` can load (`formal_reviewed_resource_ready`)
3. Expert adjudication + IAA
4. License/permission review for corpora (before shared_corpus track)
5. Paid real-LLM **inference** experiments
6. Private test split lock
7. External baseline predictions under firebench-interop-v1
8. Confidence intervals / significance tests
9. Parameter / threshold calibration and resource enrichment (not model fine-tuning)
10. When formal resource evidence is frozen, set `resource_experiment_required: true` in `paper_v1.yaml` and re-run freeze validators

Resource experiment commands: [`../../07-resource-configuration-and-large-scale-experiments.md`](../../07-resource-configuration-and-large-scale-experiments.md).
