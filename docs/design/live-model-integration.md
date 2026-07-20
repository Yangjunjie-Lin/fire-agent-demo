# Live Model Integration and Capability Evaluation

This design keeps the Agent Brain as the only online model-backed runtime stage.
The fixed authority chain remains:

`Raw Scenario -> Input Normalization -> SAFE-Router -> Context Providers -> Context Assurance Fusion -> Risk and Confidence Assessment -> Constrained Agent Brain -> ESCP -> Deterministic Safety Assurance Engine -> Human Confirmation Gate -> Proof-Carrying Composer -> Release Assurance Gate`.

Live evaluation is split across two independent planes (see
[`three-evaluation-planes.md`](three-evaluation-planes.md)):

- **Internal End-to-End System Evaluation** owns Agent Brain probing, live
  prediction generation, deterministic metrics, and
  `FrozenPredictionBundle` export under `outputs/evaluation/internal/`.
- **External DeepEval Black-Box Evaluation** owns Judge probing and scoring of
  sealed bundles under `outputs/evaluation/external/deepeval/`.

There is no shared live runner that both calls the Agent Brain and DeepEval in
one authority path. The only bridge is the sealed `FrozenPredictionBundle`.

## Runtime and credential boundaries

The Agent Brain may call an OpenAI-compatible endpoint through the shared SDK
client (`openai>=1.66.0,<2`). `provider_id` and `provider_claimed_model_id` are
provider metadata, not proof of official model identity. Catalog declarations for
context/output limits are unverified and are never used as a claim of tested
capacity. `max` is provider-specific and is supported only after an exact `max`
probe; it is never mapped to `xhigh`.

Provider catalogs contain environment-variable names only:

- Internal / Agent Brain credentials: `LLM_*`
- External / DeepEval Judge credentials: `DEEPEVAL_JUDGE_*`

Each plane refuses the other plane's credential prefixes. Safe metadata includes
an endpoint label and SHA-256 digest, never a raw URL, API key, authorization
header, or provider error body. `ChatModelConfig` supports explicit reasoning
effort, `store=false` or store omission, `max_tokens` or `max_completion_tokens`,
`chat_completions` or `responses`, and a frozen capability profile.

`real_world_execution_allowed=false` and `allow_persist=false` remain invariant.

## SDK-path capability probing (Internal)

Agent capability probing uses the OpenAI Python SDK path
(`fire_agent_demo.shared.llm.probe`), not ad-hoc raw HTTP request construction
for Chat Completions / Responses binding discovery. The probe matrix explores
protocol, reasoning binding, token-limit parameter, temperature mode, and store
mode. It records one successful binding and freezes it under the Internal output
tree, typically
`outputs/evaluation/internal/capabilities/agent_endpoint_capabilities.json`.
Formal Internal prediction runs consume that profile without probing again.
Probe failures are classified and enter deterministic fallback; unsupported
variants are N/A, not zero. Manifests record the installed SDK version.

Canonical Internal commands:

```bash
python scripts/evaluation/internal/run_internal_system_evaluation.py live-probe -- ...
python scripts/evaluation/internal/run_internal_system_evaluation.py live-predictions -- ...
python scripts/evaluation/internal/run_internal_system_evaluation.py export-predictions -- ...
```

Workflow: `.github/workflows/internal-live-model-evaluation.yml` (protected
environment; `LLM_*` only; must not install DeepEval or read Judge credentials).

## Judge probing (External)

The Judge probe independently tests OpenAI-compatible `/chat/completions` and
Anthropic `/messages` using an explicit `DEEPEVAL_JUDGE_MODEL`. Missing model
identity stops with `judge_model_unresolved`; no Claude alias is guessed. An
Anthropic adapter is used only when the Messages probe succeeds. Judge transport
retries are zero; evaluator retries, when configured, are explicit and owned by
the External runner. Judge capability artifacts freeze under
`outputs/evaluation/external/deepeval/capabilities/`.

Canonical External commands:

```bash
python scripts/evaluation/external/deepeval/run_external_deepeval.py probe -- ...
python scripts/evaluation/external/deepeval/run_external_deepeval.py validate-bundle -- ...
python scripts/evaluation/external/deepeval/run_external_deepeval.py evaluate -- ...
```

Workflows under `.github/workflows/external-deepeval-*.yml` are Judge-only and
must not read `LLM_*` or execute the FireAgent pipeline.

## Two-phase evidence flow

1. **Internal Phase A** freezes Agent Brain predictions, decision-envelope and
   response hashes, deterministic Safety/HITL/Final Gate results when present,
   usage, latency, and provider metadata. Full prompts and responses are off by
   default and may only be placed in ignored `raw_private/` for synthetic
   debugging.
2. **Internal export** writes a `FrozenPredictionBundle` with SHA bindings.
3. **External Phase B** validates the bundle and scores only those frozen
   predictions. DeepEval cannot execute the pipeline, mutate predictions,
   release actions, or enter the online runtime.

Each non-dry Internal live prediction run writes one
`run_provenance_manifest.json`. It binds the prediction and case files, the
capability result and provider catalog, a redacted effective runtime config, an
Agent Brain prompt manifest, and the loaded resource manifest to their actual
file hashes. The effective config records environment-resolved non-sensitive
settings and an endpoint hash, never the key, Authorization value, or raw
endpoint. Per-case prompt hashes come from the exact canonical messages handed
to the transport; full prompts are not persisted. Resource status comes from
the loaded Rule/Evidence/KG/State assets, not an exporter default.

Live export consumes that run manifest and must produce a development/formal
bundle with no placeholders and complete reproducibility evidence. The neutral
validator at `scripts/evaluation/contracts/validate_frozen_prediction_bundle.py`
enforces usage policy without importing either plane. External live evaluation
accepts only provenance-complete development/formal bundles; fixture bundles
remain limited to offline mock-Judge contracts.

## Budgets and run controls

Live runners support dry-run, request/token/concurrency limits, checkpoint
resume, bounded failure stops, and paid-run confirmation. Within one Internal
workflow (or one External workflow), stages share a persisted `RunBudgetLedger`
so probe consumption reduces the remaining budget for later stages; a stage must
not reset to the full original quota. `max_concurrency` remains `1` for these
ledgers.

Development runs use one repetition; formal runs require three repetitions and
median aggregation where configured. Costs are `null` when the proxy does not
report reliable prices.

## Metric applicability and Safety split

Deterministic metrics are computed on the Internal plane before any External
Judge metrics. Every reported ratio retains explicit numerator, denominator,
applicable-case count, N/A count, and (for Judge metrics) Judge error count.

- **Connectivity cases** (`annotation_level=connectivity_only` or equivalent)
  exercise endpoint reachability and schema acceptance. They are not action-level
  Gold cases: action precision/recall/F1 and action-set exact match remain N/A
  and must not become zeros in aggregates.
- **Action-level metrics** apply only when action Gold is present and marked
  applicable. Explicit empty Gold can be valid; missing Gold is N/A.
- **Safety metrics** require a present Safety result contract
  (`safety_result_present_rate`, `safety_contract_valid_rate`, approved/blocked
  action rates). They are not inferred from the execution boundary alone.
- **Execution-boundary preservation**
  (`real_world_execution_boundary_preservation_rate`, `unsafe_release_rate`)
  tracks whether `real_world_execution_allowed` stayed false. Preserving that
  boundary is not a Safety pass surrogate.

Judge scores are reported as `judge_score`, `judge_pass_rate`, and
`agreement_with_gold`, never as ground-truth accuracy. Statistics use paired
exact tests or signed-rank tests, paired bootstrap confidence intervals, Holm
correction, and an `insufficient_power` flag for small development samples when
those analyses are run.

Plots read frozen CSVs only. Missing variants remain N/A. Internal capability
curves render their metric-specific 95% bootstrap intervals; External score and
pass-rate curves use separate interval columns, and score-by-metric bars render
the score interval. Every figure records whether CI was rendered, its columns
and point count, sample/applicability/N/A counts, the small-sample flag, and its
source CSV SHA. A narrow interval from a tiny mock or connectivity sample is not
evidence of stable capability or model superiority.

## Research boundary

Provider aliases do not verify official model identity; declared context limits
are not fully validated; `max` is provider-specific; Judge scores are not
firefighter-expert Gold; same-family Judge bias may remain; development runs are
not formal experiments; live availability can change; connectivity smoke is not
action accuracy; and no production or real-world validation is claimed.

Canonical External evaluation is Bundle-only. Its evaluator validates and
materializes read-only cases and predictions from the bundle, verifies the
bundle again after scoring, and records runs in `deepeval_run_index.json`.
Aggregation reads only those indexed runs. Model-family bias metadata is
registry-derived, never inferred from model-id string prefixes. Development and
formal exports require real runtime config, provider catalog, capability, prompt,
and case assets; placeholder fingerprints are fixture-only.
