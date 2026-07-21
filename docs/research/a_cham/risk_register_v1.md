# Risk Register v1

Severity and likelihood are qualitative freeze-time assessments. Owners are
module owners, not individual people.

| Risk | Severity | Likelihood | Evidence | Mitigation | Owner module | Blocking prompt |
| --- | --- | --- | --- | --- | --- | --- |
| ATMS/TMS overlap | High | Medium | Prompt 6 now provides bounded deterministic invalidation over ACTAH but no baseline comparison | Preserve the representation/maintenance distinction and compare A-CHAM invalidation with ATMS/TMS baselines | ACTAH/A-CHAM method layer | Prompt 11 |
| Plan Repair overlap | High | Medium | Prompt 8 now separates classical edit-only repair from eight-cost MARP and an exact oracle, but the visible small set often ties | Preserve explicit baselines and cost/authority distinction; require larger preregistered comparison before novelty or superiority claims | MARP method/evaluation | Prompt 10/11 |
| Dynamic Assurance Case overlap | High | Medium | Evidence/state/provenance/certificate fields already form assurance-case-like records | Declare temporal action-centered delta/invalidation contribution and compare with assurance-case maintenance | ACTAH and evaluation | Prompt 4, 11 |
| Dependency completeness | Critical | Medium | Prompt 5 compiles all frozen structured-source cases with 100% formal/fire recall, but implicit world causality lacks independent expert gold | Retain scoped completeness assumption, version-sensitive keys, fail-closed critical gaps and independent Prompt 10 annotations; never equate fixture `COMPLETE` with world completeness | Dependency Compiler / DAP-Bench | Prompt 6/10 |
| Benchmark self-confirmation | Critical | High | Current v2 manifest says `expert_review_status=expert_review_pending` and `formal_claims_allowed=false` | Independent annotations, hidden heldout splits, oracle separation, no method-derived gold | DAP-Bench control plane | Prompt 10 |
| Scope explosion | High | High | Repository has many legacy/evaluation/control-plane surfaces and a large existing test matrix | Enforce this scope folder, prompt order, no-scope-expansion policy, and diff review | Research governance | Every prompt |
| Method-architecture duplication | High | Low | Prompt 5 has exactly one `DependencyCompiler`; Prompt 3 explicit adapter is an extractor source, while Evidence, Resource Admin and ACTAH retain distinct ownership | Keep compiler ownership in `runtime/assurance/dependency`; invalidation must consume it rather than re-extract | Contracts + method layer | Prompt 6/11 |
| Gold overfitting | High | Medium | Formal and fire fixtures are internal and visible; current exact scores can reflect finite-case coverage | Freeze cases and hashes, add hidden/adjudicated Prompt 10 sets, report errors and source limitations, prohibit runtime label imports | Dependency evaluation / DAP-Bench | Prompt 10 |
| Version/snapshot merge | Critical | Low/Medium | Incorrect dedup could collapse different rule versions or state snapshots | Identity/dedup include source version, snapshot, interval, scope, authority and source hash; negative tests freeze separation | Dependency Compiler | Prompt 6/11 |
| LLM authority leakage | Critical | Medium | `shared/llm/client.py` accepts caller but does not enforce caller allowlist; public factory exposes bypass flag | Later harden transport and add direct-caller tests; Prompt 2/3 add no model transport | Shared LLM boundary | Prompt 11 |
| Hidden runtime persistence | Critical | Medium | Dynamic state has SQLite writers and `init_*` creates tables; Supervisor checks config but storage APIs have no `allow_persist` parameter | Prompt 2/3 assurance storage remains explicit and offline; retain filesystem mutation and import-boundary tests before any hook is proposed | Dynamic state/storage | Prompt 11 |
| Evaluation leakage | Critical | Low/Medium | Static isolation checker reports zero findings; external runner scores frozen predictions using gold only in evaluator | Re-run isolation, freeze manifests, and verify runtime never imports judge/gold | Evaluation control planes | Prompt 10/11 |
| Theory-implementation mismatch | Critical | Medium | Prompt 6 maps bounded Sound Invalidation/No Stale Plan Persistence to code and tests, but evidence depends on structured-source completeness and is not a machine proof | Retain explicit assumptions, counterexample persistence, independent oracle and no claims beyond the frozen scope | A-CHAM method layer | Prompt 10-11 |
| Invalid OR construction | Critical | Low | Prompt 6 audit found ACTAH Builder validated one-member OR projections before merging and omitted the group | Builder now defers OR validation until all members are merged; OR alternative/all-failed regressions are frozen | ACTAH Builder | Prompt 11 |
| Unsafe mode classification | Critical | Low/Medium | Prompt 7 finite gold and hard-invariant tests pass, but hidden dependencies can still alter cut/dominator truth | Bind decisions to Prompt 6/graph hashes, fail closed on incomplete analysis, preserve counterexamples and require hidden/expert Prompt 10 evaluation | A-CHAM mode selector | Prompt 10/11 |
| Cut enumeration explosion | High | Medium | Minimal hitting-set enumeration is exponential despite small frozen graphs | Target-focused memoization, explicit path/cut/depth bounds, conservative incomplete status and no linearity claim | A-CHAM graph analysis | Prompt 8/10/11 |

No risk in this register authorizes a runtime behavior change during the freeze
audit.

## Prompt 10 residual risks

| Risk | Severity | Evidence | Mitigation | Blocking status |
| --- | --- | --- | --- | --- |
| Pending expert annotation | Critical | 120 curated templates have no completed independent double annotation | keep labels `UNKNOWN_GOLD`, retain protocol/templates, report pending count | blocks unconditional PASS |
| Selective scope target | Medium | development scope reduction 0.175 < 0.40 target | report paired results and do not tune hidden data | conditional limitation |
| Synthetic domain bias | High | three finite domain vocabularies | disclose Data Card limitation and cross-domain split | non-blocking for artifact |

## Prompt 9 risks

| Risk | Severity | Likelihood | Evidence | Mitigation | Owner module | Blocking prompt |
| --- | --- | --- | --- | --- | --- | --- |
| Semantic diff false negative | Critical | Low in frozen scope | ordering, version and dependency Gold/negative tests | semantic projections, ACTAH closure, full fallback, permanent counterexample | reverification/diff | Prompt 10 |
| Stale or revoked proof reuse | Critical | Low | zero stale/revoked reuse in five replays and cache tests | 22-condition policy, immutable lineage, source hash/status validation | reverification/reuse-policy | Prompt 10 |
| Raw cache treated as authority | Critical | Low | context/expiry/version rejection tests | accepted-hit distinction and mandatory authority stages | reverification/cache | Prompt 10 |
| Efficiency overclaim | Medium | Certain on visible fixture | proof/certificate reuse 0.333 < 0.400 target | `CONDITIONAL PASS`, paired statistics and hidden/larger evaluation before Prompt 10 | reverification/evaluation | Prompt 10 |
