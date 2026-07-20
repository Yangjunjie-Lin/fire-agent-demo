# ESCP implementation plan

## Strategy

Extend the existing single pipeline and resource bundle. Every new component is deterministic by default, standard-library compatible, explicitly switchable, fingerprinted, and fail-closed. Mock/API Agent Brain modes continue through the same local schemas, merger, verifier and final safety gates.

## Phase plan

| Phase | Current state | Gap and implementation | Files | Compatibility | Tests / completion |
|---|---|---|---|---|---|
| 0 | Bundle validation and 1,017-test suite exist | Add content-aware candidate selection, skipped-candidate diagnostics, unified health report, formal fail-fast and CLI aliases | modify resources loader/validation/models; add resource health and CLI scripts | retain current YAML v1 fields and loader entry points | empty/corrupt JSONL, fallback candidate, orphan, duplicate, review/fingerprint tests; existing tests pass |
| 1 | Registry v1 has rule/chunk/tool state | Registry 2.0 adds triples, paths, source docs and entity states; action support objects; N/A metric repair | modify registry and evaluation metrics | keep v1 keys as aliases | registry/support/metric tests |
| 2 | Heterogeneous legacy rule schemas | Atomic rule adapter/schema, deterministic applicability and conflict resolver | add `rules/`; add schema/config | adapt legacy records without rewriting processed assets | schema, applicability, exception, expiry, conflict, advisory and provenance tests |
| 3 | lexical substring + n-gram cosine | query decomposition, BM25, embedding provider abstraction, fusion and reranker abstraction | add `retrieval/`; wire knowledge retriever in compatible mode | old retriever remains lexical baseline/fallback | retrieval/filter/fingerprint/degraded-mode tests |
| 4 | ad-hoc one-hop expansion | typed graph, bounded expansion/PPR-equivalent ranking, stable paths, hierarchy lineage | add graph/hierarchy modules | preserve legacy graph fields in output | path validity/dedup/bounds/poison tests |
| 5 | snapshots + demo SQLite events | observation model, in-memory/SQLite/replay event store, materializer, reconciliation, freshness/conflict policy | extend `dynamic_state/` | snapshot adapter and existing DB retained | temporal, replay, stale/future/conflict/corruption tests |
| 6 | single constrained action list | callable ESCP package: adaptive policy, bounded candidate plans, proof supports, verifier, one bounded revision, conflict-to-HITL | add `agent/espc/`; integrate before safety checker | deterministic brain remains fallback; legacy agent fields preserved | allowlist, mandatory/forbidden/block/HITL/support/verifier tests |
| 7 | coarse causal ablations and partial stats | method registry, fine-grained causal switches, robustness corpus, N/A metrics, multi-seed bootstrap/paired stats | extend evaluation; add configs/scripts | protocol labels remain explicit; oracle separate | re-execution, attack, metrics and statistics tests |
| 8 | existing paper reports only | generate requested ESCP reports and reproducibility manifest from executed artifacts | add report generator and artifact outputs | no overwrite of frozen formal artifacts | report smoke, full regression and manifest validation |

## Data migration risks

- Stable processed corpora are not rewritten. Legacy assets are adapted in memory to avoid false review/authority claims.
- Missing review status remains unreviewed; no mass approval is permitted.
- Mojibake is recorded as a data-quality limitation, not repaired heuristically.
- New schemas use new versions and preserve legacy output keys during the compatibility window.
- Index/cache fingerprints include resource and provider identities; mismatch rebuilds in development and blocks formal runs.

## Versioned configuration

- `configs/espc/`: planning/verifier/revision limits and thresholds.
- `configs/retrieval/`: sparse/dense/graph/hierarchy/reranker providers and fusion.
- `configs/ablations/`: causal component switches.
- `configs/experiments/`: development multi-seed, formal example and report generation.

## Evaluation protocol

- Independent executable baselines, diagnostic interventions, causal re-execution, oracle upper bounds, mock and API runs are reported separately.
- Empty denominator is N/A with `applicable_count=0`; N/A values never enter means.
- Formal tables require approved assets, clean/fingerprinted resources and non-mock providers where configured.
- Safety hard metrics are displayed independently of aggregate scores.

## Completion standard

1. Original tests and new tests pass without paid APIs.
2. Development bundle runs with explicit `paper_eligible=false`; current formal bundle fails closed.
3. ESCP is independently callable and integrated into the sole pipeline.
4. Every selected action has a locally verifiable support object or is blocked/abstained.
5. Stale/conflicting state and evidence/rule conflict become refresh, block, degraded output, HITL or fail-closed decisions.
6. No LLM controls routing, risk, safety thresholds, HITL or final release.
7. Reports contain only measured results and preserve protocol labels.
