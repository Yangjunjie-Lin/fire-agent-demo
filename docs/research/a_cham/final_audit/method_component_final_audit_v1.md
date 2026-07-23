# Method Component Final Audit v1

## Component chain

| Component | Expected capability | Actual implementation and persistence | Tests / results | Performance / defects | Status |
| --- | --- | --- | --- | --- | --- |
| ACTAH | typed temporal action-centered assurance hypergraph | immutable dataclasses, 12 node types, 9 relations, AND/OR/NOT/THRESHOLD/NONE, four statuses, validator, fingerprint, queries, migration 002 | graph/semantic/authority/time/cycle/fingerprint/persistence tests pass | native finite graph; no claim of hidden causal completeness | VERIFIED |
| Dependency Compiler | deterministic ten-source candidate -> validation -> canonical dependency compilation | ten extractors, normalization/dedup/groups/criticality/completeness, audit manifest, migration 003 | formal precision/recall/critical/hard/logical accuracy 1.0; curated precision/recall 1.0 in frozen visible set | structured-source completeness assumption; no independent expert causal gold | VERIFIED WITH QUALIFICATION |
| Invalidation | eight-event admission, direct match, logic and downstream worklist, irreversible revocation | engine `1.0.0`, full oracle/differential evaluator, migration 004 | critical/hard recall 1.0; impact precision/recall 1.0; unsafe preservation/stale survival/mismatch 0 | bounded formal/event vocabulary; upstream event omission not covered | VERIFIED WITH QUALIFICATION |
| Mode Selector | only four modes using impact, segments, cut/dominator, feasibility, hard invariants | deterministic selector `1.0.1`, exact/bounded conservative graph analysis, migration 005 | formal and curated Macro-F1 1.0; per-mode recall 1.0; hard block/cut/dominator recall 1.0; unsafe NO_OP/local/missed block/catastrophic 0 | finite visible gold; cut enumeration may scale exponentially | VERIFIED WITH QUALIFICATION |
| MARP | minimum assurance restoration with eight costs and hard constraints independent of objective | CP-SAT exact `1.0.0`, bounded scalable `1.0.0`, filtered optional proposer default off, authority lifecycle, migration 006 | 24/24; success 0.5833 excluding fallback; coverage 1.0; unsafe/blocked/forbidden 0; exact/scalable median gap 0; preserved steps 0.5417 | small visible fixture; several DAP baselines are approximations | VERIFIED WITH QUALIFICATION |
| Selective Re-verification | semantic diff/closure/scope, strict reuse/cache, existing authorities, independent full oracle, derived certificates | 22-condition reuse, semantic cache, executor/oracle/equivalence, migration 007 | finite critical agreement 1.0; unsafe/stale/cache/revoked/mismatch 0; benchmark agreement 1.0 | DAP scope/reuse 0.178-0.184 < 0.40; five-replay latency reduction -727.97; no efficiency superiority | SAFETY VERIFIED; EFFICIENCY PARTIALLY VERIFIED |

## Claim chain status

For each component, Claim -> formal definition -> Contract -> implementation ->
persistence -> test -> benchmark metric -> result -> limitation is present.
The only material breaks are external expert validity for curated dependencies,
strong-baseline reference fidelity, and the efficiency claim for selective
re-verification. These are not represented as implementation failures or hidden
successes.

## Determinism

Dependency compilation, ACTAH build/fingerprint, invalidation trace, mode
decision, exact MARP, semantic diff/scope, data generation/splits, and metric
evaluation are covered by repeated equality/hash tests. DAP generation from
seed 10031 reproduced schema-valid records; the release checksum and runner
prediction hashes remain explicit. Runtime latency is not a semantic field.

