# Remaining Risks v1

| Risk | Severity / likelihood | Evidence | Impact | Required mitigation / acceptance test | Submission blocker |
| --- | --- | --- | --- | --- | --- |
| Expert annotation incomplete | P2 / high | 0 double-annotated, 120 pending, agreement null | blocks expert-validity and unconditional PASS | complete blind double annotation + adjudication; recompute alpha/mode/hard agreement and immutable checksum | Yes for PASS; no for CONDITIONAL PASS |
| Selective efficiency below target | P3 / certain | DAP scope 0.178-0.184 <0.40; Prompt 9 latency negative; reuse <0.40 | removes efficiency superiority claim | run frozen larger workload or retain qualified wording; acceptance is target evidence without safety-policy relaxation | No for qualified submission; yes for efficiency claim |
| Dependency completeness assumption | P1 / medium | all formal critical recall 1.0 only over structured declared sources | bounds Sound Invalidation/Repair claims | independent structured-source coverage and fail-closed missing-dependency tests | Yes for universal claim |
| Baseline approximation fidelity | P3 / medium | registry marks 8 methods approximation/offline | weakens comparative claims | implement/reference-match only within frozen scope and rerun same manifests | No for qualified artifact claim |
| Synthetic source/near-duplicate overlap | P3 / high | near duplicates 2376; evidence overlap 2397 diagnostic | external generalization risk | document provenance and add independent scenario sources without changing frozen domain/method | No safety blocker |
| Clean committed freeze | P2 / medium | current Prompt 11 workspace has code/docs and fresh run artifacts; one commit-bound test skipped | checksum/commit reproducibility | finalize commit-bound manifests in a clean checkout; rerun full matrix | Yes for artifact badge |
| Cut-set/CP-SAT scaling | P3 / medium | finite small graphs; bounded solver | runtime/efficiency generalization | larger fixed-size stress suite with timeout accounting | No current safety blocker |
| Verifier/upstream authority correctness | P1 / low/unknown | deterministic oracle assumes existing authority callbacks | theorem external validity | independent verifier audit; never claim machine proof | Yes for universal safety claim |
| Direct script install metadata | P2 / medium | A-CHAM scripts need `PYTHONPATH=src;.`; DAP modules run directly | clean-environment ergonomics | add supported install/bootstrap contract and rerun commands | Conditional artifact task |

No time estimate is made; each mitigation is inside the frozen scope and adds no
new research module.

