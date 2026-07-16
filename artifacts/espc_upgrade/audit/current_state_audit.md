# ESCP current-state audit

Audit date: 2026-07-16  
Branch and commit: `develop` at `0990f8d`  
Pre-change worktree: clean  
Claim boundary: offline research prototype only; no real-world fire-scene deployment claim.

## Executive conclusion

The repository already has a coherent single production path: deterministic input canonicalization, deterministic SAFE-Router, selected 4A/4B/4C execution, deterministic risk assessment, one constrained Agent Brain boundary, deterministic safety checking, HITL, composition, and a fail-closed final gate. The upgrade must extend this path rather than introduce a second orchestrator.

The strongest existing foundations are the safety boundary, versioned resource bundles, immutable preloading, formal-vs-development review policy, FireAgent-Bench, external evaluation isolation, and re-executed coarse module ablations. The largest method gaps are resource-candidate health selection, atomic rule semantics, genuine sparse/dense retrieval separation, typed graph paths, entity-level temporal state, action-level proof objects, a deterministic plan verifier, and protocol-complete evaluation/reporting.

## Repository and call-chain audit

### Main pipeline

`src/fire_agent_demo/pipeline/orchestrator.py::run_full_pipeline` implements the sole live path:

1. `input.canonicalize_input`
2. `safe_router.build_routing_plan` (deterministic)
3. `agent.execution_controller.execute_selected_modules`
4. `assessment.run_risk_confidence_assessment` (deterministic)
5. `agent.evidence_registry.build_evidence_registry`
6. `agent.brain_router.run_agent_brain_with_mode`
7. graph trace / evidence bundle construction
8. `agent.safety_checker.run_safety_checker`
9. `agent.human_in_the_loop.run_human_in_the_loop`
10. deterministic composer
11. `composition.final_gate.apply_final_gate`

The current safety flags preserve `real_world_execution_allowed=false`, `allow_persist=false`, and no runtime processed-asset mutation.

### 4A rule layer

- Assets: `data/processed/4A_cag_rules/{stable_rules,safety_constraints,sop_templates}.jsonl`.
- Runtime: `knowledge/rule_matcher.py`, resource loader/validator, and selected-module execution.
- Measured loaded records: 480; all are candidate/unreviewed under current policy.
- Legacy provenance references are intact: all loaded rule-like records resolve to an existing source chunk after the existing compatibility loader normalizes their record kinds.
- Existing schemas are heterogeneous (`rule_id`, `constraint_id`, and `sop_template_id` families), not Atomic Rule-CAG 2.0.
- Missing semantics: nested source object, structured scope/conditions, deontic normalization, authority rank, effective periods, exceptions/supersession/conflict resolution, and deterministic applicability results.
- Raw source quote is generally retained as `evidence_quote`, but source authority/version/hash metadata is incomplete at rule-object level.

### 4B evidence/KG layer

- Assets: 1,618 chunks and 359 triples; files are non-empty and parseable.
- Referential audit: zero orphan triples against loaded chunk IDs; zero duplicate chunk/triple IDs reported by the current normalized validator.
- Every evidence chunk has page metadata and `content_sha256`; however, all 1,618 chunks lack `review_status`, so they are development-only.
- Current retriever combines substring scoring, character n-gram cosine, matched triples, and one-hop graph expansion. It calls this `hybrid_vector_graphrag`; the n-gram vector is not a genuine dense embedding backend.
- Candidate selection uses the first existing filename, even when empty or invalid. Loader diagnostics do not record skipped candidates.
- There is no BM25 index abstraction, embedding provider abstraction, reranker provider, typed graph store, stable graph-path ID, PPR, or hierarchical summary lineage.

### 4C dynamic state

- Assets: mock JSON snapshots plus an optional SQLite demo backend.
- SQLite already has entities, latest state, and state events, but the runtime evidence registry records tool-result keys rather than observation/entity-level state IDs.
- Snapshot records have timestamps, TTL, confidence and source fields in several nested sections, but not a uniform observation schema with `observation_id`, received time, reliability, review status, supersession and conflict records.
- Missing: event-store interface parity across in-memory/SQLite/replay, materialization, history query, deterministic multi-source reconciliation, future/stale validation at proof time, and conflict-to-HITL mapping.

### Agent Brain, action catalog and safety

- Modes `deterministic`, `llm_mock`, and `llm_api` share the constrained decision envelope and local validation/fallback path.
- The action catalog is deterministic and LLM output is allowlist-validated; mandatory actions, blocked actions and confirmations are re-merged and safety-checked.
- Risk, HITL and final release remain deterministic.
- Current Evidence Registry v1 only indexes rule, evidence chunk and tool-level state records. It omits triple, graph path, source document and concrete observation records, and metadata is too thin for proof validation.
- Action supports are selected heuristically and attached as lists; there is no first-class proof-carrying support object or deterministic plan-verification decision.
- The current pipeline generates a single action sequence rather than bounded candidate plans.

### Evaluation, ablations and statistics

- FireAgent-Bench, full-pipeline evaluation, module tracks, interop evaluation and DeepEval external isolation are present.
- Coarse causal ablations re-run disabled live stages. Several older baselines are correctly labeled diagnostic trace interventions, while `legacy_query_router` is an independent re-execution.
- Missing named method registry for the requested retrieval/planning baselines and fine-grained component switches.
- Existing code contains legacy empty-denominator behavior that returns `1.0` for some action/evidence metrics. Newer module-track/external aggregation code already supports N/A, so the older functions require migration.
- Native versus post-hoc citations and baseline protocols are partially separated in FireAgent-Bench, but ESCP reports do not yet exist.
- Bootstrap utilities exist; a unified multi-seed paired comparison with effect size and multiple-comparison correction is incomplete.

## Resource-health snapshot

| Check | Result before upgrade |
|---|---:|
| 4A loaded records | 480 |
| 4B evidence chunks | 1,618 |
| 4B triples | 359 |
| Orphan triples | 0 |
| Orphan legacy rule references | 0 |
| Duplicate normalized chunk IDs | 0 |
| Duplicate normalized triple IDs | 0 |
| Chunk page metadata complete | 1,618 / 1,618 |
| Chunk content hash complete | 1,618 / 1,618 |
| Chunk review status complete | 0 / 1,618 |
| Candidate rules | 480 / 480 |
| Candidate triples | 359 / 359 |
| Development bundle | loads, not formal eligible |
| Formal bundle | fails closed on unreviewed assets |

## Hidden issues

1. Processed Chinese text and several source-code keyword constants contain mojibake. Repairing the corpus without authoritative raw documents would alter stable processed assets, so this upgrade must report rather than silently rewrite it.
2. `find_first_existing_file` accepts empty/corrupt candidates and loaders do not expose candidate-skip provenance.
3. Dangling triples are warnings even for formal `require_triples=true`; formal mode must treat them as blocking.
4. Evidence chunks with missing review status are correctly rejected by formal policy but the development report does not clearly emit `paper_eligible=false` plus a warning.
5. Bundle fingerprints cover selected files, but there is no configured expected fingerprint for mismatch enforcement.
6. The Registry uses tool names as state IDs, weakening entity-level traceability.
7. Current “vector” similarity is lexical n-gram cosine and must be renamed as lexical fallback.
8. Some older metrics reward an empty denominator with 1.0.
9. Current graph traces are not typed proof paths and are built after the Agent Brain, so they cannot support action selection/verifier input.

## Baseline test evidence

- Command: `python -m pytest -q`
- Result: 1,009 passed, 8 skipped, 0 failed (1,017 collected).
- Real API calls: none.
- Paid usage: none.
- Formal bundle validation: expected failure on candidate/missing-review assets.

## Items that cannot be completed from current assets

- Expert review/approval of 4A/4B resources.
- Correct reconstruction of mojibake text without authoritative raw documents.
- Independent multi-annotator labels, adjudication and defensible IAA results.
- External holdout, cross-domain validation, large-scale expert-labeled evaluation and formal multi-model API experiments.
- Claims of real BMS integration or real-world operational efficacy.
