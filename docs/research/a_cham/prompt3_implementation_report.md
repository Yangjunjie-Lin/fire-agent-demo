# Prompt 3 Implementation Report

## Result

Prompt 3 adds one offline normalization and initial-assurance compilation path
over the existing ESCP/Safety/HITL/Final Gate outputs. The normal orchestrator
does not call it, and no existing runtime output or authority is changed.

The implementation result is `PASS`: Prompt 3-specific tests, the required
runtime regressions, architecture/evaluation isolation checks and the full
offline test suite pass without a paid or network model call.

## Authority audit result

| Source capability | Actual producer/authority | Mapping |
| --- | --- | --- |
| candidate and selected actions | Agent Brain candidate source; ESCP selection authority | normalized with catalog validation; never certificate authority |
| ordering, preconditions and proof supports | ESCP candidate planner, support binder and verifier | explicit PlanStep/PlanDependency records only |
| action safety | Deterministic Safety Assurance Engine | monotonic certificate input; deny cannot be downgraded |
| confirmation | HITL requirement and release receipt | explicit Confirmation dependency; required is not confirmed |
| release | Final Gate | explicit Release Obligation and certificate eligibility input |
| state | existing context/state source | immutable StateSnapshot and state dependency binding |

The full source-field audit is in `escp_assurance_adapter_v1.md`; dependency
semantics are in `dependency_mapping_manifest_v1.md`.

## Implemented

- `NormalizedAssuranceRuntimeResult` strict intermediate Contract.
- Catalog/order/cycle validation and fail-closed normalization statuses.
- Prompt 2-compatible v2 PlanVersion hash projection that excludes display text
  and rationale from authoritative identity.
- Explicit Rule, Evidence, State, Precondition, Confirmation, Resource,
  Authority and Release Obligation mapping.
- `DependencyCompilationReport` with completeness state and stable hash.
- Action and plan initial certificates with fixed proof-payload schema.
- CertificateDependency links for valid and failed dependencies.
- Lifecycle events for snapshot linking, plan compilation, dependency mapping,
  certificate compilation and certificate links.
- Transactional `InitialAssuranceCompilationService`, dry-run and stable retry.
- Offline script `scripts/a_cham/compile_initial_assurance.py`.

## Explicitly deferred

ACTAH, transitive dependency compilation, OR/THRESHOLD inference,
invalidation/propagation, certificate auto-revocation, four-mode selection,
MARP, selective re-verification, cache reuse and DAP-Bench remain deferred.
The current completeness report is single-run explicit-field completeness, not
Critical Dependency Recall or a formal A-CHAM property.

## Tests

| Command | Result |
| --- | --- |
| `pytest -q tests/assurance` | 51 passed |
| decision/ESCP/Safety/output regression set | 251 passed |
| architecture/security/pipeline regression set | 166 passed |
| dynamic-state regression set | 10 passed |
| internal/external/benchmark-contract evaluation set | 309 passed |
| `pytest -q` with network LLM disabled | 1710 passed, 8 skipped, 0 failed |
| `ruff check` / `ruff format` / `compileall` | passed |
| canonical architecture, naming and evaluation architecture checks | passed; zero forbidden findings |

The 8 full-suite skips are existing environment/artifact conditions: one stale
commit-bound result registry in the uncommitted workspace, one missing formal
validator fixture, and six unsupported Windows symbolic-link cases. No Prompt
3 test is skipped. `mypy` and `pyright` are not configured or installed, so no
type-check success is claimed.

The offline script was executed twice against the same explicit local database.
The first call wrote a `VERIFIED` plan certificate with `ELIGIBLE` release
eligibility; the second returned `already_exists=true` with identical plan,
snapshot and hash identities. Direct source-tree execution requires
`PYTHONPATH=src` because this repository has no install metadata; the initial
import-only failure without that environment setting wrote no data.

Prompt 2 regression tests remain unchanged and continue to cover migration,
repository and legacy `state_events` behavior. No paid API or model call was
used.

## Compatibility

Prompt 2 v1 contracts and `adapters/existing_results.py` remain available.
Prompt 3's `a-cham-plan-version-v2` is accepted alongside v1; the default
Pipeline remains persistence-free and `allow_persist=false`. The new service
uses only repositories and an explicit database connection.

## File groups

- `runtime/assurance/contracts/normalized.py` and PlanVersion v2 additions:
  strict normalized input, completeness report and stable authoritative hash.
- `runtime/assurance/adapters/{runtime_input,plan_adapter,dependency_adapter,certificate_adapter,service}.py`:
  canonical normalization, compilation and transaction path.
- `tests/assurance/test_prompt3_*.py` and `prompt3_fixtures.py`: authority,
  fail-closed, deterministic, rollback, idempotency and round-trip evidence.
- `scripts/a_cham/compile_initial_assurance.py`: explicit offline demonstration.
- Prompt 3 documents in this directory: mapping, semantics and implementation
  evidence. All changes are offline/additive and do not alter default runtime
  behavior.

## Known limitations

- Completeness means all currently declared explicit fields were mapped; it is
  not the Prompt 5 dependency-completeness oracle.
- The deterministic demo scenario does not require HITL, so its summary has no
  Confirmation row; required/approved/rejected confirmation mappings are
  covered by the Prompt 3 fixture tests.
- ACTAH, temporal invalidation, certificate revocation propagation, mode
  selection, repair and selective verification remain unimplemented.

## Prompt 4 preconditions

Prompt 4 may consume the normalized action/step/dependency/certificate records
as ACTAH input. It must not replace ESCP, Safety, HITL or Final Gate authority,
and it must preserve the distinction between explicit relations compiled here
and the future temporal hypergraph representation.
