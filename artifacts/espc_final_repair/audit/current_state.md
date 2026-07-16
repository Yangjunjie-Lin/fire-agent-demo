# ESCP Final Repair — Current State Audit

Audit timestamp: 2026-07-16 (Asia/Shanghai)

## Git and artifact identity

- Local branch: `develop`
- Local `develop` HEAD: `c92fa04fceae8ed7e27dd8c7da5f61eca8564c0d`
- `origin/develop` HEAD after fetch: `c92fa04fceae8ed7e27dd8c7da5f61eca8564c0d`
- `origin/main` HEAD after fetch: `65ce3f737a2e8978e4a5d1af8e98f865f64bacee`
- Working tree at audit start: clean
- Previous development manifest path: `artifacts/espc_repair/manifests/development_manifest.json`
- Previous manifest file SHA256: `7d806b3e5472f07d97cc227cb5b372abae35b1d6f9810d25de1890774fab95e5`
- Previous manifest recorded commit: `8cb713803bad7029a25ed694d8b9e156943f4711`
- Previous manifest status: `development_dirty` (`dirty=true`)
- Previous JUnit SHA256: `23c499ffd994b58bd78583815cf77325821d65b9d433da76f9f45d937c5348ab`
- Previous JUnit commit SHA: unavailable; the XML has no git/commit property. Its companion manifest points to the old commit above.

The previous manifest and JUnit are therefore stale evidence and are not accepted as proof for the current `develop` HEAD.

## Adaptive retrieval code-path audit

| Level | Current actual path at audit start | Finding |
|---|---|---|
| R0 | `select_retrieval_level` → controller early return | No adaptive 4B call, but no explicit approved/applicable-rule sufficiency enforcement or component trace. |
| R1 | controller → orchestrator `_adaptive_retrieve` → `retrieve_evidence` | Executes the same hybrid/graph/hierarchy main retriever as other levels; not sparse-only. |
| R2 | controller → orchestrator `_adaptive_retrieve` → `retrieve_evidence` | Same path as R1/R3; provider differentiation is not controlled by the level. |
| R3 | controller → orchestrator `_adaptive_retrieve` → `retrieve_evidence` | Same path as R1/R2; no level-owned PPR/hierarchy call trace. |
| R4 | controller → orchestrator `_adaptive_state_refresh` → `build_evidence_registry` | Does not call Tool Runner or a state backend. It rebuilds from the old `dynamic_state` payload. |
| R5 | controller → `_adaptive_retrieve` with level/topics/conflicts copied into the incident | Does not independently execute support-side and contradiction-side directed queries or authority comparison. |

After adaptive retrieval, `run_espc` is called against the new registry, but catalog action support IDs are not explicitly rebound through a round-aware action support refresh. New evidence can therefore remain unbound, while stale IDs can survive in the action payload.

## Proof and graph audit

- `_semantic_relevance` returns `0.75` when semantic metadata is absent.
- Entailment is inferred mainly from token overlap and a relevance threshold of `0.25`.
- Explicit binding conflates existence with semantic support.
- Typed graph node/edge enums include some action-related types, but graph construction remains evidence/incident centered.
- Proof validation checks node/edge membership only when optional registry ID lists exist and does not strictly require the path endpoint to be the current Action or its Precondition.
- Graph paths do not consistently carry `action_id`, `start_node_id`, `end_node_id`, edge types, and an action-centered status.

## Gold, ablation, seed, robustness, and CI audit

- Ablation metrics directly read `gold.required_actions`, `gold.blocked_actions`, and `gold.evidence_topics`; there is no unified Gold Adapter.
- Existing implemented causal runners: 14. Existing declared-but-not-implemented causal methods: 28.
- The ablation CLI defaults to `--case-limit 3` and labels runs with a seed that is not accepted by `run_full_pipeline`.
- Benchmark counts: dev 300 cases (no action/topic gold), seed_curated 50 cases (all have required actions; 46 have evidence topics), challenge 10 cases (no required actions/topics).
- Existing robustness registry contains 20 attacks; the runner invokes isolated module handlers, not the full pipeline.
- Dense and reranker mock classes exist, but adaptive R2 does not own and verify their execution traces/fingerprints.
- `.github/workflows/python-tests.yml` triggers on all pushes and pull requests, but it lacks the requested focused ESCP repair, Gold Adapter, full-pipeline robustness, JUnit generation/upload, and manifest consistency commands.
- No GitHub Actions run was triggered or verified during this audit.

## Second-round closure evidence

- Final local HEAD remains `c92fa04fceae8ed7e27dd8c7da5f61eca8564c0d`; no commit, push, merge, PR, or remote workflow dispatch was performed.
- Final working tree is dirty by design because this requested repair remains uncommitted. The new manifest records `dirty=true`, `manifest_status=development_dirty`, and `formal_eligibility=false`.
- Final JUnit: 1116 total, 1108 passed, 0 failed, 8 skipped, exit code 0.
- Final JUnit SHA256: `44d243ee97c10fa1146ecb5351b67fefea9a9ffc4d12856d990fd85b4263a569`; its `git_commit_sha` property matches the current HEAD.
- R0–R5 now execute through `execute_retrieval_level`; level-specific component traces and call counts are tested.
- R4 invokes a state backend/Tool Runner boundary and records observation/materialization/reconciliation counts and state/observation deltas.
- Adaptive replan calls round-aware `rebind_action_supports` before proof rebuild, scoring, selection, and verification.
- Proof metadata-sparse relevance is zero; deterministic entailment distinguishes supports/contradicts/mentions/unknown.
- The registry now carries an Action-centered typed graph and strict action/precondition endpoint validation.
- Causal ablation smoke: 39 implemented methods × 3 cases = 117 completed runs, 0 failures. Three declared methods remain explicitly not implemented.
- Development full case split: 300 cases for the full-system method, 0 failures. This is explicitly `full_case_partial_method_matrix`, not a complete 39-method development matrix.
- Robustness: module-level 20/20 and full-pipeline 10/10, reported separately.
- Production dense/reranker remain disabled; deterministic mock providers were executed offline and fingerprinted.
- CI workflow YAML and commands were locally validated. Remote CI was not executed or verifiably observed in this environment.
