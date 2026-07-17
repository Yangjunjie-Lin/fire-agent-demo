# ESCP Final Repair — Unresolved Gap Matrix

This matrix records code-observed gaps at the start of the second repair round. Old artifact pass claims are intentionally excluded.

| ID | Gap | Evidence at audit start | Required closure |
|---|---|---|---|
| G01 | R0–R5 are not execution-distinct | R1/R2/R3 call the same `retrieve_evidence` path | Unified level executor with per-component call trace and bounded fail-closed behavior |
| G02 | R4 is not a real refresh | Registry rebuilt from old `dynamic_state` | Reinvoke Tool Runner/backend, observation materialization, reconciliation, and state diff |
| G03 | No stable post-retrieval action rebinding | Replan reuses agent action payload | Round-aware `rebind_action_supports`, diff, proof rebuild, rescore/reselect/reverify |
| G04 | Missing metadata over-scores relevance | Hard-coded relevance `0.75` | Zero/unknown relevance; formal rejection; critical supports require semantic entailment |
| G05 | Entailment is overlap-dominant | Relevance threshold becomes `entails` | Deterministic claim/relation/precondition baseline and provider boundary |
| G06 | Graph is not action-centered | Incident/evidence graph dominates | Action, Precondition and Constraint nodes/edges in registry graph |
| G07 | Path endpoint is weakly checked | No strict current-action endpoint requirement | Endpoint/continuity/registry/chunk/contradiction validation |
| G08 | Critical causal ablations missing | 28 declared methods not implemented | Real feature switches, trace validation, tests; retain honest not_implemented status elsewhere |
| G09 | Ablation default is three cases | CLI `--case-limit 3` | Default full split and explicit smoke mode/output |
| G10 | Gold mapping causes N/A | Direct schema guessing in runner | Unified schema-aware adapter and metric applicability reasons/counts |
| G11 | Seed semantics false | Seed recorded but not passed | Pipeline seed context or deterministic `not_applicable` status |
| G12 | Robustness is module-level only | 20 isolated attack handlers | At least ten full-pipeline adversarial cases and invariant assertions |
| G13 | Manifest is stale/dirty | Old commit `8cb7138…`; current `c92fa04…` | New current-run manifest with truthful dirty/formal status |
| G14 | Current commit lacks CI evidence | Workflow not focused; no verified run | Update workflow, validate locally, state remote execution truthfully |
| G15 | Dense/reranker not proven in R2 | Mock classes exist but level execution not traced | Execute offline mock providers in tests; record ranks, gain, fallback and fingerprints |

## Closure status

| ID | Status | Evidence |
|---|---|---|
| G01 | Closed | R0–R5 unified executor plus per-level call-count tests |
| G02 | Closed | R4 backend/materialization/reconciliation counters and state/observation diff |
| G03 | Closed | Round-aware rebind diff; stale/rejected removal; replan-change test |
| G04 | Closed | Missing metadata relevance is zero/unknown; formal rejection test |
| G05 | Closed for offline deterministic baseline | Structured relation/topic/claim/rule/state entailment; local/API providers remain optional |
| G06 | Closed | Action/Precondition nodes and typed proof edges are materialized in the registry |
| G07 | Closed | Endpoint, continuity, registry membership, chunk, contradiction, and confidence validation |
| G08 | Closed for prioritized methods | 39 implemented runners; 3 methods remain explicitly `not_implemented` |
| G09 | Closed | `--case-limit 0` default; explicit smoke mode/limit and distinct outputs |
| G10 | Closed | Schema-aware Gold Adapter and N/A-safe metrics with applicability/reasons |
| G11 | Closed | Deterministic runs report `experiment_seed=null`, `seed_status=not_applicable`; mock provider seed tested |
| G12 | Closed | Ten complete-pipeline adversarial cases in addition to the 20 module tests |
| G13 | Closed for development evidence | New manifest matches current HEAD and truthfully records dirty/ineligible status |
| G14 | Partially closed | Workflow updated and locally validated; no remote run executed/verified |
| G15 | Closed for offline mock reality | Mock dense/reranker execute in R2; production remains disabled |
