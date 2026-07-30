# Prompt 5 Implementation Report

## Result

`PASS` for the bounded Prompt 5 scope. The repository now has one deterministic
Dependency Compiler, ten versioned extractors, strict candidates, independent
completeness expectations, immutable audit persistence, certificate/ACTAH
closure, offline CLI and two leakage-separated gold sets. No invalidation,
mode selection, repair or re-verification algorithm was added.

## Environment

- Repository: `Yangjunjie-Lin/fire-agent-demo` local checkout
- Branch: `feat/research-grade-evaluation-hardening` (unchanged)
- Commit baseline: `05fc258 feat: harden research evaluation and evidence gating`
- Python: 3.12.6
- Database: SQLite 3.45.3 through `sqlite3`
- Migration framework: repository-local ledger, now migrations 001-003
- Prompt 1: conditional pass; shared LLM direct-caller gap remains documented
- Prompts 2-4: pass in the retained uncommitted workspace

## Implemented

- `dependency/contracts.py`: candidate, source bundle, expectation, logical
  group, completeness, audit manifest and persisted compilation records.
- `dependency/extractors/`: ten deterministic structured extractors.
- `normalization.py`, `deduplication.py`, `criticality.py`, `validation.py`,
  `grouping.py`, `canonical.py`: canonical compilation stages.
- `expectations.py`, `completeness.py`: independent expected set and scoped
  completeness assumption.
- `metrics.py`, `evaluation/`: exact semantic gold evaluator.
- `service.py`: Prompt 3 -> dependencies -> certificates -> ACTAH -> immutable
  SQLite transaction with stable retry identity.
- migration `003_dependency_compiler_audit` and typed repositories.
- `scripts/a_cham/compile_dependencies.py`: explicit offline closure and Gate.

Prompt 3 gained only the additive `ignore_existing` keyword used by Prompt 5 to
reconstruct the original explicit source bundle on retry. Its default behavior
and runtime API remain unchanged.

## Persistence result

The verified offline fixture compiled 22 candidates into 22 canonical
dependencies with status `COMPLETE`. It created deterministic certificates,
certificate links and a valid ACTAH snapshot. Two identical CLI invocations
produced compilation hash
`4ce80ef9e29785ece9248426bbc3a11292be3965dfe59f0f690f21883b4dd268`
and ACTAH fingerprint
`85aeb3c3f9664dd92295b3f1e3a92a8c0b97487334255f1dbb50eb9ee99f6ef5`;
the second returned `already_exists=true`. These identities apply only to the
fixed fixture/config and are not global method claims.

## Test evidence

- Contract/normalization tests cover lifecycle, JSON/database round-trip,
  enum/schema/time/confidence rejection, catalog external action rejection,
  exact/version/snapshot dedup and explicit logical groups.
- Evaluation tests freeze all 20 formal cases, 10 fire cases, hard thresholds,
  empty-set metrics, all-ten-extractor coverage and label/compiler isolation.
- Service tests cover success, idempotency, five injected write failures,
  rollback/no orphan rows, immutable audit rows, corruption detection, FKs,
  missing HITL and Final Gate deny preservation.
- Migration tests cover empty/existing/repeated 001-003 upgrades and injected
  atomic 003 failure.
- Final offline full regression: `1836 passed, 8 skipped, 6 warnings` in
  `785.33s`; zero failures. Skips are one stale committed-result freeze, one
  absent optional fixture and six unavailable Windows symlink capabilities.
  No paid API is used.

## Compatibility and authority

Normal runtime output is unchanged and compilation remains an explicit offline
call. The compiler preserves catalog IDs, source verdicts, Safety/HITL/Final
Gate denies and certificate issuer authority. It cannot call an LLM, approve a
dependency, issue a certificate, release a plan or write to an external system.
Evaluation fixtures and labels never enter runtime.

Dependency completeness and graph/release completeness are intentionally not
equated: a fully enumerated dependency set may still yield an incomplete ACTAH
and non-eligible certificate when Safety/HITL/Final Gate denies. Negative
service tests freeze this fail-closed behavior.

`real_world_execution_allowed=false` and `allow_persist=false` remain present
in the runtime fixture and emitted artifact summary. Local SQLite research
persistence is explicit and is not external/real-world persistence.

## Known limits and Prompt 6 entry

The completeness assumption covers structured enumerable sources, not hidden
world causality. FIRE_CURATED is internal rather than independently adjudicated.
No transitive closure is claimed. The compiler produces stable typed ACTAH
dependencies with zero missing critical dependencies/hard blockers on the
frozen formal and offline closure, so Prompt 6 may consume the result.

Prompt 6 must implement and separately prove affected-set propagation, Sound
Invalidation and No Stale Plan Persistence. It must not reinterpret the Prompt
5 `COMPLETE` status as proof of those properties and must retain the same
fail-closed source/version/snapshot semantics.
