# Prompt Sequence v1

Prompt 1 is the current research baseline freeze audit. The following eleven
prompts are frozen in order and have explicit entry conditions.

| Prompt | Deliverable | Entry condition | Exit condition |
| --- | --- | --- | --- |
| 1 | Repository audit and scope freeze | repository readable; branch/commit/status recorded | ten v1 freeze documents, tests and gaps recorded |
| 2 | Schema / DB contracts | Prompt 1 complete; no unresolved architecture contradiction | versioned contracts, migration ledger, repositories and offline round-trip closures; no online persistence |
| 3 | ESCP Adapter | Prompt 2 schemas validated | strict normalized input, v2 PlanVersion, explicit dependency/certificate lineage, rollback and idempotency evidence |
| 4 | ACTAH | Prompt 3 adapter frozen | deterministic temporal heterogeneous hypergraph representation |
| 5 | Dependency Compiler | Prompt 4 node/edge vocabulary frozen | `PASS`: one deterministic compiler, ten extractors, typed index/audit persistence; formal/fire hard gates pass |
| 6 | Sound Invalidation | Prompt 5 compiler and negative tests pass | `PASS`: eight events, logical/impact closure, immutable revocation, release lifecycle and zero critical differential mismatch |
| 7 | Assurance-Aware Mode Selector | Prompt 6 invalidation contract and severity semantics pass | `PASS`: unique deterministic selector emits only `NO_OP`, `LOCAL_REPAIR`, `GLOBAL_REPLAN`, or `IMMEDIATE_SAFE_BLOCK`; all frozen safety gates pass |
| 8 | MARP | Prompt 7 selects repair modes and hard obligations are frozen | `PASS`: exact/scalable restoration, full existing gates, immutable accepted lifecycle; all frozen internal gates pass |
| 9 | Selective Re-verification | Prompt 8 output and restoration proof frozen | `CONDITIONAL PASS`: selective verifier, independent incremental/full equivalence, immutable derived lineage, scope/latency evidence and zero safety-gate failures |
| 10 | DAP-Bench | Prompts 2-9 artifacts and oracle frozen | three-domain temporal benchmark, hidden splits, leakage report, manifest and adjudication plan |
| 11 | Final Audit | all earlier gates complete and artifact tree clean | formal-property evidence matrix, reproduction report, claim boundary and release decision |

## Prompt 2 entry decision for this audit

**Decision: Prompt 2 implementation complete.** The offline contract and
migration foundation is present, but this does not close the following later
blockers:

1. The shared LLM direct-caller gap must remain explicitly out of scope or be
   fixed under a separately approved safety-hardening change; Prompt 2 must not
   silently widen model authority.
2. The storage contract must still be integrated only through an explicit
   offline boundary; existing SQLite writers in
   `runtime/stages/context/state/runtime_state/database.py` and `temporal.py`
   remain outside the A-CHAM store.

Prompt 2 handles the missing A-CHAM schemas, plan versions, certificate lineage,
and migration policy. It cannot claim cross-time maintenance until Prompts 4-9
pass. Prompt 3 preserved this explicit adapter boundary.

## Prompt 4 entry decision after Prompt 3

**Decision: eligible; Prompt 3 regression gates passed.** The normalized input,
step identity, explicit dependencies, certificate links and provenance are
stable ACTAH builder inputs. Prompt 4 remains prohibited from adding dependency
closure, invalidation, mode selection or repair behavior.

## Prompt 5 entry decision after Prompt 4

**Decision: eligible after final Prompt 4 regression gates.** ACTAH v1 freezes
the twelve node types, nine relations, five logical operators, four statuses,
authority/provenance, local temporal semantics, validator error codes and
snapshot format. Prompt 5 may implement automatic dependency compilation only;
it may not add invalidation propagation or reinterpret ACTAH as safety authority.

## Prompt 6 entry decision after Prompt 5

**Decision: eligible.** Formal critical dependency recall, hard-blocker recall
and logical-group accuracy are 100%; the curated fire thresholds pass; the
offline closure has no critical missing dependency; compiler/ACTAH hashes and
database retries are stable. Prompt 6 must consume the existing compiler output
and may add only sound invalidation behavior. It may not duplicate extraction,
select a mode, repair a plan or claim cross-time properties before its own
formal gates pass.

## Prompt 7 entry decision after Prompt 6

**Decision: eligible.** Critical Invalidation Recall and Hard Block
Invalidation Recall are 100%; Unsafe Preservation and Stale Certificate
Survival are zero; critical incremental/full mismatch is zero. Soundness
assumptions are explicit, release revocation is persisted, and affected
Action/step scope is deterministic. Prompt 7 may only select among the four
frozen modes and must not repair, reissue certificates or override
Safety/HITL/Final Gate.

## Prompt 8 entry decision after Prompt 7

**Decision: eligible for bounded internal artifact work.** Formal and
FIRE_CURATED mode Macro-F1 are 1.000; Hard Block, Critical Cut and Critical
Dominator Recall are 100%; missed immediate blocks, unsafe NO_OP,
unsafe LOCAL_REPAIR and catastrophic errors are zero. Segment, scope,
constraint, trace and decision hashes are deterministic. Prompt 8 may solve
only the selected scope and must independently prove hard-obligation coverage;
it may not treat Prompt 7 feasibility as a completed repair or release.

## Prompt 9 entry decision after Prompt 8

**Decision: eligible for bounded internal artifact work.** The frozen 24-case
repair suite is 24/24 correct; accepted hard-obligation coverage is 1.000;
unsafe acceptance and blocked/forbidden violations are zero; exact small-case
and scalable median optimality gaps are zero. Accepted repairs create a new
PlanVersion, Dependency Compilation, certificates, and ACTAH snapshot only
after all existing gates pass. Prompt 9 may implement affected-scope
re-verification and equivalence evidence only; it may not reinterpret MARP
feasibility as release authority or restore an old certificate.

## Frozen stop conditions

Stop and return to audit if a prompt proposes a fifth mode, new Agent, second
free-decision model, action-catalog change, top-level package move, runtime
output change, online persistence, or release-authority change. Such a change
is `SCOPE_EXPANSION_BLOCKED` and requires a new scope version.

## Prompt 9 exit decision

The offline closure has critical verdict agreement 1.000 and zero unsafe
incremental acceptance, stale-certificate survival, invalid-cache acceptance,
revoked reuse and critical mismatch across the recorded replays and finite
model. Scope reduction is 0.500, while latency reduction is -727.974 and
proof/certificate reuse is 0.333 against the 0.400 internal target. Prompt 10
therefore remains blocked pending broader evaluation; no reuse condition is
relaxed to improve these numbers.

## Prompt 10 exit decision

`CONDITIONAL PASS`. DAP-Bench v1 is materialized at 2,400 trajectories across
three frozen domains and three source layers with 20% hidden final, 11 fixed
methods, A1-A14 registry, independent evaluator, checksums, and offline CI
entrypoints. Formal safety and leakage gates are satisfied on scored records.
The curated layer is pending real double annotation and development selective
scope reduction is 17.5%, so no publication-ready or Prompt 11-ready claim is
made.
