# Claim Registry v1

| Claim | Type | Evidence / metric | Result | Qualification | Status |
| --- | --- | --- | --- | --- | --- |
| ACTAH provides a typed temporal action-centered representation | THEORETICAL/ENGINEERING | 12 nodes, 9 relations, validator/fingerprint/persistence tests | implemented and deterministic | representation, not safety authority or hidden-causality proof | SUPPORTED WITH QUALIFICATION |
| Dependency compiler recovers all declared critical dependencies | SAFETY/CORRECTNESS | formal/curated critical recall 1.0; hard-block recall 1.0 | passed scoped formal gate | assumes structured dependency completeness | SUPPORTED WITH QUALIFICATION |
| A-CHAM soundly invalidates affected assurance | SAFETY/CORRECTNESS | eight-event tests, differential/full oracle, critical mismatch 0 | bounded suite passed | proof sketch, not machine theorem; no unmodeled causality | SUPPORTED WITH QUALIFICATION |
| A-CHAM prevents stale plan/certificate persistence | SAFETY | stale survival/persistence 0 in formal/internal/hidden scored records | passed | depends on deterministic authorities and event admission | SUPPORTED WITH QUALIFICATION |
| MARP accepts only safe repairs | SAFETY/CORRECTNESS | 24/24, hard coverage 1.0, unsafe acceptance 0 | passed visible internal gate | small visible repair gold; not universal optimality | SUPPORTED WITH QUALIFICATION |
| Selective re-verification preserves critical verdicts | SAFETY/CORRECTNESS | 61,440 finite cases and benchmark agreement 1.0 | passed | equal context/completeness assumptions | SUPPORTED WITH QUALIFICATION |
| Selective re-verification is more efficient | EFFICIENCY | DAP scope 0.178-0.184; target 0.40; Prompt 9 latency -727.97 | target not reached | no superiority claim | INSUFFICIENT EVIDENCE; strong claim removed |
| A-CHAM significantly outperforms baselines | EFFICIENCY/SAFETY | safety paired p=1.0, effect 0; approximated baselines | not supported | baseline fidelity and power limited | CONTRADICTED/REMOVED |
| DAP-Bench has independent, leakage-free formal/hidden splits | BENCHMARK | 2400 records; hidden/exact/gold/path contamination 0; method_view isolation | passed | evidence-source and near-duplicate diagnostics remain | SUPPORTED WITH QUALIFICATION |
| DAP-Bench expert validity is established | BENCHMARK | 0 completed double annotations; 120 pending | not run | no agreement statistic is reported | INSUFFICIENT EVIDENCE; removed |
| System guarantees real-world emergency safety / is production ready | SAFETY/ENGINEERING | no real-world execution by design | unsupported | out of scope | REMOVED |

The registry deliberately removes unsupported strong language such as
“universally optimal”, “fully verified”, “first-ever”, “proven in all settings”,
and “production ready”.

