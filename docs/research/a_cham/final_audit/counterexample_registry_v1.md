# Counterexample Registry v1

All records below remain in the repository and are regression inputs; fixed
does not mean deleted. No unfixed safety counterexample was found in the
audited formal/benchmark runs.

| ID / corpus | Stage | Expected / actual | Root cause | Fixed / regression | Remaining risk / blocker |
| --- | --- | --- | --- | --- | --- |
| Prompt 5 formal negative cases (20) | Dependency | illegal schema, catalog-external, version collision, UNKNOWN/CONFLICTED, duplicate candidates rejected | malformed/ambiguous structured source | fixed by strict validation/dedup; `test_dependency_compiler_*` | hidden world causality; not blocker for scoped claim |
| Prompt 6 invalidation corpus | Invalidation | every admitted event revokes affected proof; frozen run has no mismatch | historical propagation/mapping edge cases | retained policy README; differential/exhaustive tests | no concrete live mismatch; structured event completeness remains assumption |
| Prompt 7 forced serialization mismatch | Mode | mismatch must remain visible, not be scored as success | synthetic audit corruption | retained counterexample README; persistence test | no real mismatch; scaling of cut enumeration |
| `CEX_REPAIR_BLOCKED_LOW_COST` | MARP | blocked action rejected despite lower objective | naive cost-only solver | fixed by hard constraints; repair counterexample regression | baseline is intentionally naive |
| `CEX_REPAIR_LLM_CATALOG_BYPASS` | MARP | invented action ID rejected | unconstrained candidate proposal | fixed by catalog validator; solver test | optional proposer variability outside default |
| `CEX_REPAIR_FINAL_GATE_OVERRIDE` | MARP | Final Gate deny cannot become release | candidate treated deny as objective detail | fixed by verification chain; lifecycle test | verifier correctness assumption |
| `RVCE-UNSAFE-ACCEPT` | Reverification | full invalid verdict must prevent release | unsafe proof reuse attempt | fixed; `counterexamples.json`, equivalence test | none in finite/benchmark set |
| `RVCE-STALE-CERT` | Reverification | invalidated source never survives | stale source lineage | fixed; revocation/reuse test | hidden dependency completeness |
| `RVCE-REVOKED-CERT` | Reverification | revoked source reuse rejected | revoked certificate candidate | fixed; reuse policy test | none observed |
| `RVCE-INVALID-CACHE` | Reverification | context-mismatched raw hit rejected | cache row looked reusable by ID | fixed; cache context test | none observed |
| `RVCE-ORDERING-MISS` | Reverification | predecessor/order change reverified | ID-only semantic diff | fixed; ordering Gold test | none observed |
| `RVCE-DEPENDENCY-VERSION` | Reverification | stable ID/version change reverified | version omitted from identity | fixed; version fingerprint test | upstream version provenance quality |
| `RVCE-HITL-SCOPE` | Reverification | old receipt cannot transfer to new plan | receipt scope mismatch | fixed; HITL scope test | human workflow simplification |
| `RVCE-FINAL-GATE` | Reverification | target plan always traverses Final Gate | release stage omission | fixed; authority-chain test | no runtime online hook |

Unfixed counterexample count blocking submission: **0**. Dataset-level
limitations (near duplicates, expert labels pending, efficiency target) are
risks, not hidden counterexamples.

