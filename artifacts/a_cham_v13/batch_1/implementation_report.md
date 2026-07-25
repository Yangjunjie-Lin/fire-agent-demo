# A-CHAM v13 Batch 1 Implementation Report

## 1. Exact starting commit

- Branch: `develop`
- Commit: `cca22796133bc01a131492ab2cd61a83240a1e4f`
- Commit subject: `Centralize package checksum policy and refresh frozen manifests`
- After `git fetch origin develop`: `origin/develop...HEAD = 0 0`
- Starting `origin/main...HEAD = 0 37`

## 2. Initial working tree

`git status --short` was empty and `git diff --check` exited 0. No branch switch, commit, push, merge or PR was performed.

## 3. Modified files

New workflow: `.github/workflows/a-cham-pcf-v13.yml`.

New configs: `configs/research/a_cham_v13/research_contract_v13.yaml`, `configs/research/a_cham_v13/reproducibility.yaml`.

New schemas: `schemas/research/a_cham_v13/research_contract_v13.schema.json`, `full_certification_history_v1.schema.json`, `proof_commitment_v1.schema.json`, `proof_commitment_frontier_v1.schema.json`, `release_contract_v1.schema.json`.

New package files: `src/fire_agent_demo/runtime/assurance/pcf/{__init__,enums,errors,contracts,history,commitments,lifecycle,canonical,fingerprint,serialization,validation,adapters,shadow,service,research_contract}.py`.

New CLIs: `scripts/research/validate_a_cham_v13_contract.py`, `export_pcf_shadow_fixture.py`, `validate_pcf_fixture.py`, `check_pcf_encoding_invariance.py`.

New tests: `tests/assurance/pcf/{__init__,conftest,test_research_contract,test_history_contract,test_commitment_contract,test_lifecycle_transitions,test_release_episode_contract,test_canonicalization,test_encoding_invariance,test_identity_sensitivity,test_audit_decision_separation,test_adapter_completeness,test_shadow_noninterference,test_schema_roundtrip,test_failure_closed}.py`.

New docs: `docs/research/a_cham_v13/{README,00_current_to_pcf_gap_audit,01_research_contract,02_full_history_semantics,03_proof_commitments,04_lifecycle_semantics,05_pcf_representation,06_canonicalization,07_existing_actah_adapter,08_shadow_mode,09_batch_1_limitations}.md`.

New artifacts: `artifacts/a_cham_v13/batch_1/current_to_pcf_gap_audit.json` and this report.

One existing utility changed: `scripts/submission/validate_artifact_checksums.py`. It adds `.mjs` to the already permitted text/EOL portability set and corrects the existing frozen prediction checksum key to its actual nested relative path. No expected checksum, Gold, baseline or formal artifact was changed.

## 4. New architecture tree

```text
pcf/
|-- contracts.py          # residual plan, proof DAG, release, audit and interface contracts
|-- commitments.py        # ProofCommitment and typed dependencies
|-- history.py            # FullCertificationHistory and cross-reference validation
|-- lifecycle.py          # closed four-state transition relation
|-- canonical.py          # ProofCommitmentFrontier and canonicalization
|-- fingerprint.py        # canonical hash API
|-- serialization.py      # strict JSON loaders
|-- validation.py         # Draft 2020-12 schema validation
|-- adapters.py           # conservative ACTAH compatibility adapters
|-- shadow.py             # non-interfering shadow diagnostic
|-- service.py            # explicit-selection-only compilation
|-- research_contract.py  # machine-checkable research contract
|-- enums.py / errors.py / __init__.py
```

## 5. Old-to-new mapping

- `StateSnapshot` -> `current_observable_state` projection, partial.
- `PlanVersion` -> `ResidualPlan`; completed steps become future-relevance summaries, not log copies.
- ACTAH nodes/hyperedges -> proof facts and typed dependencies when acyclic. ACTAH cycles are preserved as relation payload and reported as unknown DAG semantics; no direction is invented.
- `AssuranceCertificate` -> partial `ProofCommitment`; `verification_status` is not commitment lifecycle.
- `issued_by` -> authority identity only when explicit.
- confirmation/evidence/release identities -> mapped only when explicit; otherwise `unknown_fields`.
- `AChamEngine` remains the compatibility orchestrator and is unchanged.

## 6. Research Contract summary

Central object: Proof-Commitment Frontier. Source: ACTAH Full Certification History. Target: PCF. All seven theorem targets are `TARGET_NOT_PROVED`. Five assumptions and ten kill criteria are frozen. Unknown fields and result fields are rejected.

## 7. FullCertificationHistory fields

`history_id`, `current_observable_state`, `residual_plan`, `proof_derivation_graph`, `proof_commitments`, `release_contract`, `current_release_episode`, `audit_log_reference`, `environment_interface`, `history_version`, `schema_version`.

## 8. ProofCommitment fields

`commitment_id`, `commitment_type`, `subject_id`, `supporter_id`, `source_id`, `authority_id`, `human_approval_id`, `release_episode_id`, `lifecycle`, four typed proof-field partitions, two future interfaces, typed `dependencies`, validity interval, `provenance_hash`, `schema_version`.

## 9. Lifecycle transition table

| From | To | Result |
|---|---|---|
| MUTABLE | BOUND | allowed |
| BOUND | CONSUMED | allowed |
| BOUND | DISCHARGED | allowed |
| CONSUMED | DISCHARGED | allowed |
| any other pair | any | fail closed |

## 10. PCF canonicalization rules

Canonicalization sorts maps and declared set-like fields, derives proof-node IDs from semantic content/dependency signatures, alpha-renames declared local and auxiliary variables by semantic occurrence, and hashes canonical JSON with SHA-256. The stored form/hash are revalidated on load. `Can(Can(F)) = Can(F)` is tested.

## 11. Ignored encoding details

Python addresses, dict insertion order, nonsemantic collection order, temporary proof-node numbering, serialization whitespace, declared SAT/Tseitin names, safe local alpha names, derivation order and excluded audit-log positions.

## 12. Preserved semantic identities

Action, plan step, causal supporter, evidence source, authority, HITL approval, release episode, commitment type/lifecycle/consumed fields, dispatch-token version, future-readable/future-mutable interface and typed dependencies.

## 13. Shadow non-interference evidence

The real A-CHAM `NO_OP` fixture is run before and after shadow construction. Tests compare selected mode, release eligibility, Safety invariant projection, HITL/reverification outcome, Final Gate/release projection, plan version, certificate disposition, result hash and zero LLM calls. The result is unchanged. Without explicit selection, status is `PCF_NOT_COMPILED`.

## 14. Schema validation

All five schemas are Draft 2020-12. Contract objects reject additional properties; closed enums, timestamps, SHA-256 hashes and versions are checked in schema, with Python validation for cross-references, DAG acyclicity, lifecycle partitions and canonical form/hash consistency. Round-trip tests pass.

## 15-17. Commands and actual results

| Command | Result |
|---|---|
| `git status --short` | exit 0; no output (initial worktree clean) |
| `git branch --show-current` | exit 0; `develop` |
| `git rev-parse HEAD` | exit 0; `cca22796133bc01a131492ab2cd61a83240a1e4f` |
| `git log -1 --oneline` | exit 0; `cca2279 Centralize package checksum policy and refresh frozen manifests` |
| `git diff --check` (initial) | exit 0; no output |
| `git rev-list --left-right --count origin/main...HEAD` | exit 0; `0 37` |
| `git fetch origin develop` | exit 0; local and remote develop identical |
| `python -m pip install -e ".[dev]"` | exit 0 |
| `python scripts/research/validate_a_cham_v13_contract.py` | exit 0; contract valid; 7 targets not proved |
| `ruff check src/fire_agent_demo/runtime/assurance/pcf scripts/research tests/assurance/pcf` | exit 0 |
| `python -m compileall -q src/fire_agent_demo/runtime/assurance/pcf scripts/research tests/assurance/pcf` | exit 0 |
| `pytest -q tests/assurance/pcf` | 44 passed, 0 failed, 0 skipped |
| `pytest -q tests/assurance tests/component_assurance tests/architecture` | 507 passed, 0 failed, 0 skipped |
| `pytest -q tests/stages tests/integration tests/security` | 606 passed, 0 failed, 1 skipped |
| first `pytest -q` | tool timeout at 600 s; no final count |
| second `pytest -q` before portability correction | 2206 passed, 2 failed, 9 skipped; both Windows checksum portability defects |
| focused submission-readiness rerun | 7 passed |
| final `pytest -q` | 2208 passed, 0 failed, 9 skipped, 6 warnings |
| repository safety validator | PASS; 0 secret/privacy/absolute-path/oversize/ignored findings |
| `git diff --check` (final) | exit 0 |

The nine skips are not counted as passes:

| Test | Skip reason | Environment dependency | Effect on Batch 1 claims |
|---|---|---|---|
| `test_registry_commit_matches_head_when_present` | `result_registry` commit is stale versus uncommitted HEAD | Clean committed formal freeze | None; this batch is explicitly prohibited from committing and does not alter the registry. |
| `test_formal_validator_requires_jsonschema` | Formal-validator fixture missing | Optional formal-release fixture | None; PCF schema validation ran directly and passed. |
| `test_write_outputs_rejects_dangling_symlink_when_supported` | Symbolic links unavailable | Windows symlink privilege/support | None; unrelated evaluation output hardening. |
| `test_write_outputs_rejects_json_symlink_parent_before_any_write` | Directory symbolic links unavailable | Windows symlink privilege/support | None; unrelated evaluation output hardening. |
| `test_write_outputs_rejects_markdown_symlink_parent_before_any_write` | Directory symbolic links unavailable | Windows symlink privilege/support | None; unrelated evaluation output hardening. |
| `test_write_outputs_rejects_symlink_alias_when_supported` | Symbolic links unavailable | Windows symlink privilege/support | None; unrelated evaluation output hardening. |
| `test_write_outputs_rejects_symlink_to_directory_when_supported` | Symbolic links unavailable | Windows symlink privilege/support | None; unrelated evaluation output hardening. |
| `test_write_outputs_rejects_symlink_to_regular_file_when_supported` | Symbolic links unavailable | Windows symlink privilege/support | None; unrelated evaluation output hardening. |
| `test_symlink_escape_is_rejected` | Symlink creation unavailable | Windows symlink privilege/support | None; unrelated vision-path hardening. |

## 18. Unresolved issues

Explicit frontier selection may be incomplete or overinclusive. Existing ACTAH cycles cannot be reinterpreted as proof derivation without new source semantics. Adapter lifecycle/source/supporter/approval/release fields remain unknown where the source does not record them. Formal-freeze tests requiring a committed HEAD remain skipped by design.

## 19. Batch 2 input conditions

Batch 2 must define a finite continuation-context language, typed impact semantics, legal release/recovery observations, an authoritative treatment of cyclic ACTAH relations, and fixtures with explicit lifecycle/supporter/source/authority/approval/episode identities. Only then may `Rel(H)` and impact-separating tests be implemented. Minimax and width/FPT work remain later tasks.

## 20. Required declarations

- Full abstraction not proved.
- Minimality not proved.
- Continuation game not implemented.
- FPT not proved.
- Real-world execution disabled.
- Persistence disabled.
