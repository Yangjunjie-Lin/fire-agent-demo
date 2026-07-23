# ESCP Assurance Adapter v1

Status: `PROMPT_3_IMPLEMENTED`. This is an explicit offline post-run adapter.
It does not run ESCP, Safety, HITL, Composer or Final Gate and is not imported by
the default Pipeline.

## Current object audit

| Current object/field | Source file and producer | Consumer/authority | Mapping | Missing information | Target |
| --- | --- | --- | --- | --- | --- |
| scene/incident ID | pipeline input/incident fields | runtime trace identity | `DIRECT` when present; otherwise `UNKNOWN` and invalid | some legacy payloads omit both | normalized result |
| current operational state | `runtime_state/database.py`, explicit `state_input` | Context state authority | `DIRECT` | no inferred state relation | `StateSnapshot` |
| action catalog | `agent_brain/catalog.py` | ESCP allowlist authority | `DIRECT` | catalog version is derived as a deterministic hash | normalized catalog |
| candidate actions | Agent Brain constrained output | ESCP input only | `DIRECT` | candidate rationale is non-authoritative | normalization audit |
| selected actions | `escp.run_escp` | ESCP | `DIRECT` | cleared by ESCP on invalid plan | PlanStep source |
| selected plan/order | `candidate_planner.py`, `run_escp` | ESCP | `DIRECT` | malformed legacy ordering is rejected | `PlanVersion` |
| dependencies/preconditions | `candidate_planner.generate_candidate_plans` | ESCP verifier | `DIRECT` | no transitive closure | `PlanDependency(PRECONDITION)` |
| rule support | `support_paths.build_support.rule_supports` | ESCP support binding | `DIRECT` | missing record remains `UNKNOWN` | `PlanDependency(RULE)` |
| evidence support | `support_paths.build_support.evidence_supports` | ESCP support binding | `DIRECT` | retrieval alone is not support | `PlanDependency(EVIDENCE)` |
| state support | `support_paths.build_support.state_supports` | ESCP/state authority | `DIRECT` | no safety-impact propagation | `PlanDependency(STATE)` |
| support score | `build_support.support_score` | ESCP verifier | `DIRECT` | not re-scored by adapter | dependency confidence/proof |
| stale/conflict status | `build_support`, `plan_verifier.verify_plan` | ESCP verifier | `DIRECT` | temporal update semantics deferred | dependency status |
| mandatory/forbidden/blocked | Agent Brain deterministic envelope | ESCP/Safety | `DIRECT` | none inferred | normalized constraints/release obligations |
| HITL requirements | Safety `required_confirmations` | HITL authority | `DIRECT` | absent receipt is `UNKNOWN` | confirmation dependencies |
| HITL receipt | `hitl/receipt.py` | HITL authority | `DIRECT` | legacy payload may lack receipt hash | confirmation dependencies/proof |
| ESCP verification | `plan_verifier.verify_plan` | ESCP | `DIRECT` | no re-verification | normalized verification |
| Safety result | `safety/checker/service.py` | Deterministic Safety authority | `DIRECT` | missing result is incomplete | certificate input |
| Final Gate result/release | `output/final_gate/service.py` | release authority | `DIRECT` | missing/deny never becomes eligible | release obligation/certificate input |
| authority/provenance | stage schemas, policy/resource versions | originating stage | `PARTIAL` for legacy version gaps | unknown versions remain critical missing | dependencies/certificates |
| proof/failure reasons | ESCP proof and verifier arrays | ESCP/Safety | `DERIVABLE_DETERMINISTICALLY` by stable projection | raw runtime object and prompts are excluded | proof payload |

## Normalization pipeline

`normalize_runtime_result()` copies and allowlists existing fields into
`NormalizedAssuranceRuntimeResult`. It validates catalog membership, selected
plan identity, duplicate actions, dependency references, order and cycles. It
does not mutate the input. Unknown optional top-level fields are ignored with a
warning; unknown Contract fields remain rejected by strict deserialization.

Structural/catalog/order defects produce `INVALID`. Missing Safety, Final Gate
or required HITL receipt produces `INCOMPLETE`. Missing resource/policy versions
produce `PARTIAL` and later critical unknown dependencies. No default can turn
these states into a valid/releasable certificate.

## PlanVersion compilation

`compile_plan_version()` emits `a-cham-plan-version-v2`. Steps contain stable
IDs, ordinal/index, canonical action ID, status, predecessor/dependency step
IDs, source candidate reference and a rationale reference. Catalog-external and
duplicate actions are rejected before persistence.

The v2 hash includes plan/version/snapshot identity, ordered authoritative step
fields, completion, resource/policy/verifier versions and ESCP verification
status. Display labels, rationale text and metadata are excluded. The v1 Prompt
2 hash rule remains supported for existing records.

## Authority and transaction boundary

`InitialAssuranceCompilationService` uses Prompt 2 repositories inside one
SQLite transaction:

```text
StateSnapshot -> PlanVersion -> PlanDependency -> AssuranceCertificate
              -> CertificateDependency -> AssuranceEvent
```

Any write error rolls the unit back. Stable IDs make retries return the existing
bundle when its hash matches; a collision with different content is an error.
Dry-run compiles without inserting rows. The service never invokes a model,
does not recreate planning/safety decisions and cannot override a deny.

## Legacy compatibility

The Prompt 2 functions in `adapters/existing_results.py` remain available for
v1 callers. Prompt 3 adds one v2 path rather than a second PlanVersion or
certificate system. Legacy missing identifiers and authority versions remain
explicitly incomplete.
