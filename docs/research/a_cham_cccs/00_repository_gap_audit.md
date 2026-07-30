# CCCS Repository Gap Audit

Audit date: 2026-07-25. Starting branch: `develop`. Starting commit:
`ce24542f9960b8e4268516dafbb96e4cc3a9449b`. The starting worktree was clean;
`origin/develop...HEAD` was `0 0` after fetching `origin develop`.

This document separates reusable infrastructure from research claims. It does
not relabel the existing PCF v13, DAP-Bench v1, or A-CHAM artifacts as the
Context-Fibred Open-Product Quotient reference implementation.

## Inventory and disposition

| Path | Observed scope | Disposition |
|---|---|---|
| `src/fire_agent_demo/runtime/assurance/pcf/` | 15 files: explicit PCF contracts, lifecycle, adapters, canonicalization and shadow export | `LEGACY_RESEARCH_BASELINE`; `DO_NOT_TOUCH_RUNTIME`; input adapter only |
| `src/fire_agent_demo/runtime/assurance/reverification/` | 25 files: current-context selective/full reverification, caches, baselines and Gold tests | `LEGACY_RESEARCH_BASELINE`; current-context evidence, not universal release |
| `benchmarks/dap_bench/` | 54 files: frozen v1 generator, gold, registry, eleven common-I/O methods and evaluators | `LEGACY_RESEARCH_BASELINE`; keep frozen and never call its A-CHAM heuristic a formal reproduction |
| `scripts/a_cham/` | 10 deterministic offline experiment and reproduction scripts | `REUSE_AS_INFRASTRUCTURE` for legacy artifacts; not CCCS semantics |
| `tests/assurance/` | 69 runtime, ACTAH, PCF, invalidation, MARP and reverification regression tests | `REUSE_AS_INFRASTRUCTURE`; regression oracle only |
| `tests/dap_bench/` | 2 governance and gold-blind benchmark tests | `REUSE_AS_INFRASTRUCTURE`; no CCCS theorem evidence |
| `configs/research/a_cham_v13/` | Frozen PCF v13 research object and reproducibility contract | `LEGACY_RESEARCH_BASELINE`; do not mutate to CCCS |
| `docs/research/a_cham_v13/` | 11 gap, contract, lifecycle, canonicalization and adapter documents | `LEGACY_RESEARCH_BASELINE`; historical record |
| `.github/workflows/a-cham-pcf-v13.yml` | PCF v13 contract, schema, targeted tests and runtime regression CI | `REUSE_AS_INFRASTRUCTURE`; separate workflow required for CCCS |
| `.github/workflows/a-cham-submission-readiness.yml` | Committed-artifact and repository safety gates | `REUSE_AS_INFRASTRUCTURE`; no paid/network use permitted |
| `.github/workflows/dap-bench.yml` | DAP-Bench v1 smoke/full benchmark CI | `REUSE_AS_INFRASTRUCTURE`; frozen legacy line |
| `src/fire_agent_demo/runtime/assurance/` | Online authority-chain implementation, including Safety Checker/HITL boundaries | `DO_NOT_TOUCH_RUNTIME`; CCCS package is isolated under `research/` |
| `src/fire_agent_demo/research/a_cham_cccs/` | New source calculus, joint feature quotient, open product and exhaustive oracle | `REPLACE_WITH_REFERENCE_IMPLEMENTATION`; offline Batch 0-1 vertical slice |

## Explicit legacy labels

The current `benchmarks/dap_bench` method ID `A-CHAM` is a **legacy heuristic
adapter**. It is not an implementation of the frozen CCCS theory. The old ID is
preserved for reproducibility, but new CCCS experiments must use independent IDs
such as `A-CHAM-CCCS-Reference`, `A-CHAM-CCCS-Factorised`, and
`A-CHAM-CCCS-Oracle`. Legacy methods are marked
`paper_baseline_eligible: false`, `implementation_fidelity: HEURISTIC_ADAPTER`,
and `formal_algorithm_reproduction: false` in the baseline registry.

## Architectural boundary

The existing online chain remains:

```text
Input Canonicalization -> Incident Parsing -> SAFE-Router -> Context Providers
-> Evidence Registry -> Risk Assessment -> Agent Brain -> ESCP
-> Safety Checker -> HITL -> Composer -> Final Gate
```

The new package does not import or mutate online authority state, does not call
an LLM, does not persist, and does not grant real-world execution. An eventual
adapter may be added only after reference/oracle, transition, release and
coherence gates are independently closed; this batch does not add one.

## Current gap and honest boundary

The vertical slice now contains source compilation, a joint finite history-proof
quotient, an open product retaining context/resource/certificate state, and an
independent bounded oracle. GCSI, CART, joint factor compilation, two-slice
lossless factors, constructor DSL, universal release, tri-layer coherence,
Proper-Cut accounting, paper artifact reproduction, and the optional FireAgent
adapter remain unimplemented. Their contract statuses are intentionally
`NOT_IMPLEMENTED`; no test result is promoted to `PROVED` or
`FORMALLY_VERIFIED`.

