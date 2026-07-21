# Implementation Dependency Map v1

## Required order

```text
Prompt 1 audit/freeze
        |
        v
Prompt 2 versioned schema + DB contracts
        |
        v
Prompt 3 ESCP assurance adapter
        |
        v
Prompt 4 ACTAH representation
        |
        v
Prompt 5 dependency compilation
        |
        v
Prompt 6 sound invalidation
        |
        v
Prompt 7 four-mode selector
        |
        v
Prompt 8 minimum assurance restoration
        |
        v
Prompt 9 selective re-verification
        |
        v
Prompt 10 DAP-Bench
        |
        v
Prompt 11 final audit and artifact freeze
```

Prompt 3 exit evidence is present in `runtime/assurance/adapters`: normalized
runtime Contract, v2 PlanVersion compiler, explicit dependency report, initial
certificate compiler, lifecycle events and transactional service. Prompt 4 may
consume these records but must not reinterpret explicit mapping completeness as
Prompt 5 transitive dependency completeness.

Prompt 4 exit evidence is present in `runtime/assurance/graph`: the frozen
node/relation/operator vocabulary, temporal and authority Contracts,
deterministic builder/validator, semantic fingerprint, structural queries and
immutable snapshot repository. Prompt 5 must extend compilation into these
types rather than create a competing graph or alter Prompt 3 records.

Prompt 5 exit evidence is present in `runtime/assurance/dependency`: one
deterministic compiler, ten source extractors, version/snapshot-sensitive
normalization and deduplication, relation/authority/temporal validation,
explicit logical groups, independent completeness expectations, audit storage
and gold metrics. Prompt 6 must consume these canonical `PlanDependency` and
ACTAH records; it must not add a second compiler or silently infer dependencies
inside invalidation propagation.

Prompt 6 exit evidence is present in `runtime/assurance/invalidation`: the
canonical change event and admission path, direct mapper, logical/worklist
closure, immutable graph update, certificate revocation, lifecycle persistence,
independent full oracle, differential metrics and counterexample writer. Prompt
7 may consume affected scope and the two Boolean safety facts; it must not
reinterpret them as an already-selected mode or perform repair.

Prompt 7 exit evidence is present in `runtime/assurance/mode_selection`: one
closed Mode Decision Contract, target-focused cuts/dominators, affected
segments, fixed assumptions, verified alternatives, local feasibility, hard
invariants, fixed-order selector, decision trace, migration 005, baselines and
gold evaluation. Prompt 8 may consume only its scope/constraint facts; it may
not treat `LOCAL_REPAIR/FEASIBLE` as an already repaired or releasable plan.

Prompt 8 exit evidence is present in `runtime/assurance/repair`: the versioned
MARP input/cost/solution Contracts, one hard-constraint compiler, eight-cost
objective, canonical OR-Tools CP-SAT oracle, bounded scalable solver, existing
ESCP/Safety/HITL/Composer/Final Gate pipeline, accepted lifecycle, migration
006, fixed baselines and 24-case evaluator. Prompt 9 may consume only an
accepted new PlanVersion and its new dependency/certificate/ACTAH lineage; it
must not cache or selectively verify a pending, blocked, fallback-only, or
unverified candidate.

Prompt 2 exit evidence is now present in the offline assurance package:
contracts, migration ledger, repositories, explicit adapters and round-trip
tests. This is a storage foundation only; it does not authorize Prompt 4-10
algorithms or connect persistence to the online orchestrator.

## Sequencing constraints

- Prompt 2 must precede every A-CHAM algorithm prompt: no algorithm may invent
  a private state, plan-version, delta, or certificate schema.
- Prompt 3 must precede Prompt 4 if the ACTAH builder consumes ESCP records;
  otherwise the graph would duplicate an unstable adapter boundary.
- Prompt 5 cannot run in parallel with Prompt 4 because compilation depends on
  the frozen ACTAH node/edge vocabulary.
- Prompt 6 follows the now-frozen Prompt 5 compiler because invalidation recall
  depends on the exact compiled index and completeness assumption.
- Prompt 7 now follows the frozen Prompt 6 result Contract; it cannot bypass a
  hard block, critical assurance loss or false completeness precondition.
- Prompt 7 and Prompt 8 are sequential: the selector chooses whether repair is
  allowed; MARP implements only the selected repair mode.
- Prompt 9 follows Prompt 8 because re-verification must consume the accepted
  repaired PlanVersion and new restoration lineage, never a solver candidate
  alone.
- Prompt 10 follows Prompts 2-9 so benchmark gold can be generated from the
  actual formal oracle, not an implementation guess.
- Prompt 11 is last and cannot certify a partial artifact set.

## Permitted parallel work

After Prompt 2 contracts are frozen, documentation of formal properties,
baseline design, and implementation test scaffolding may proceed in parallel
provided none changes runtime behavior. Prompt 10 data-quality tooling and
Prompt 11 report templates may be prepared in parallel only after their input
schemas are frozen.

## Mandatory reuse

- Reuse `stage_registry.py`, `stage_contracts.py`, `evidence_registry.py`,
  `action_support.py`, `plan_verifier.py`, `safety/checker/assurance.py`,
  `hitl/receipt.py`, and `output/final_gate/release_certificate.py` as
  authority and lineage sources.
- Reuse existing canonical action IDs and action catalog business content.
- Reuse current state stores only through the Prompt 2 adapter; do not create a
  competing state authority.
- Reuse frozen prediction-bundle, split, leakage, and manifest validators for
  DAP-Bench artifact discipline.

## Forbidden rewrites

- Do not rewrite the top-level pipeline or move packages.
- Do not rewrite ESCP, Safety Checker, HITL, Composer, or Final Gate authority.
- Do not add a model call to any stage other than Agent Brain.
- Do not add an Agent, a fifth mode, field execution, or online persistence.

## Dependency ownership

`runtime/contracts` remains the authority contract owner; `runtime/stages` owns
stage behavior; `control_planes/evaluation` owns benchmark/evaluation artifacts;
`shared` owns provider-neutral serialization/storage primitives only. The
Pipeline Supervisor remains a scheduler and cannot become an A-CHAM decision
owner.

## Prompt 9 exit evidence

`runtime/assurance/reverification` now owns one canonical semantic
diff/closure/scope pipeline, 22-condition certificate reuse, semantic v2 cache
validation, selective ESCP/Safety/HITL/Final Gate execution, independent Full
Oracle, equivalence checker, derived certificate issuer and migration 007
persistence. It consumes only accepted Prompt 8 lineage and never modifies a
PlanVersion or introduces a verifier/cache/certificate authority. The result
is conditional because the visible fixture's proof-reuse ratio is 0.333.

## Prompt 10 ownership

`benchmarks/dap_bench` is a research control-plane package and does not copy
production runtime code. Its generator/oracle, simulator, baselines, runner,
evaluator, statistics, reports, and release manifests are independently owned;
the runner receives only the public instance projection. `artifacts/dap_bench`
contains immutable per-run outputs. Gold is evaluator-only and never enters
runtime authority.
