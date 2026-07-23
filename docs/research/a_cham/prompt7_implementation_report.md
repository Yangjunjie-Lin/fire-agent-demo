# Prompt 7 Implementation Report

## Result and Prompt 6 prerequisite

`PASS` for the bounded Prompt 7 scope. Prompt 6 entry values remain Critical
Invalidation Recall 1.000, Hard Block Invalidation Recall 1.000, Unsafe
Preservation 0.000, Stale Certificate Survival 0.000 and zero critical
incremental/full mismatch. No Prompt 5/6 remediation was required.

The repository now has one deterministic selector and one Mode Decision
Contract limited to `NO_OP`, `LOCAL_REPAIR`, `GLOBAL_REPLAN`, and
`IMMEDIATE_SAFE_BLOCK`. It adds no repair, replan execution, certificate
reissue, selective verification, online hook or model authority.

## Implemented components

- `mode_selection/contracts.py`, `enums.py`, `config.py`, `reason_codes.py`:
  fixed vocabularies, typed analysis/decision records and stable hashes.
- `graph_paths.py`, `cuts.py`, `dominators.py`: target-focused AND/OR assurance
  paths, exact/bounded minimal cuts and assurance dominators.
- `segments.py`, `impact.py`: dependency-connected PlanStep regions and
  structural impact features.
- `assumptions.py`, `alternatives.py`, `feasibility.py`, `invariants.py`:
  fixed global assumptions, verified alternatives, local possibility and hard
  safety/HITL/release checks.
- `selector.py`, `pipeline.py`: unique fixed-order four-mode decision and trace.
- `baselines.py`, `evaluation.py`, `counterexamples.py`: four isolated
  baselines, cost-sensitive metrics and append-only replay fixtures.
- migration `005_mode_selection_runs`, repositories and `service.py`: atomic,
  immutable and idempotent offline persistence with six lifecycle events.
- `scripts/a_cham/select_assurance_mode.py`: complete Prompt 6 -> Prompt 7 ->
  persistence -> gold -> baseline offline closure.

## Fixed offline decision

The Rule supersession fixture has 29 nodes/58 edges, one affected segment, one
critical affected Action, two revoked certificates and no affected obligation,
unknown/conflicted critical object or global assumption failure. Thirteen
targets yield 28 minimal cuts, two invalidated critical cuts, 28 dominator
memberships and one invalidated critical dominator. Both analyses are exact and
complete.

Prompt 6 reports `hard_block_detected=false`, but the sole future step is the
next executable step and its Action is INVALID. Hard-invariant analysis emits
`NEXT_ACTION_UNSAFE`, so the selected mode is
`IMMEDIATE_SAFE_BLOCK/DECIDED`. Simultaneous critical cut/dominator and lost
alternative facts remain in the reason codes for later global replan scope.

Selector version is `1.0.1`. Decision ID is
`AMODE_42807C4903CC40196AADA72A`; the frozen 20-replay decision hash is
`a763166e5e0163256268f70839cdf57bb24ab240a6f17e5063cd43dd1dd34d0d`.

## Persistence and offline closure

Migration 005 adds immutable `mode_selection_runs` and `mode_decisions` with
FKs to PlanVersion and the Prompt 6 run. One transaction writes the run,
complete nested analysis, decision/trace and lifecycle events. Failure injection
after run, decision or events leaves no Prompt 7 row/event. Equal propagation,
graph, selector and config identity returns the original decision. PlanVersion,
Prompt 6 result and certificates are never modified.

The offline command is:

```powershell
$env:PYTHONPATH='src;.'
python scripts/a_cham/select_assurance_mode.py `
  --db outputs/a_cham_prompt7.sqlite `
  --output outputs/a_cham_prompt7_summary.json `
  --replays 20
```

It passes Formal and Fire gates, persistence read-back, same-hash replay and the
fixed offline case without network/model/API/device access.

## Evaluation and tests

Formal 20 and FIRE_CURATED 15 both report Accuracy/Macro-F1 1.000, Hard Block,
Critical Cut and Critical Dominator Recall 1.000, zero missed immediate blocks,
zero unsafe NO_OP/LOCAL_REPAIR and zero catastrophic errors. Baseline results
and limitations are in `mode_selection_evaluation_v1.md`.

Prompt 7 tests cover Contracts/schema, feature extraction, segments, AND/OR
cuts, dominators, alternatives, global assumptions, local feasibility, hard
invariants, all 35 gold cases, priority/fail-closed/determinism, baselines,
migration, transaction rollback, immutable history and counterexample format.
The assurance suite reports 265 passed. The full repository reports 1924
passed, 8 skipped and 6 warnings; skips are the pre-existing stale commit-bound
freeze, absent optional fixture and Windows symlink-capability cases, with no
Prompt 7 skip.

## Defects and boundaries

Development found and fixed one graph-direction defect: treating incoming
`DEPENDS_ON` like incoming guarantee support created false certificate/release
cycles. Prompt 7 now follows stored dependent-to-dependency direction exactly
as Prompt 6 does. It also canonicalizes nested run payload JSON so first-write
and read-back values are identical, restores immutable Prompt 6 propagation
payloads for repeated artifact runs, recomputes declared action-catalog
membership, and marks THRESHOLD proof terms conservative rather than exact. No
gold label or Prompt 6 safety verdict was changed.

FIRE_CURATED remains internally visible and not independently adjudicated.
Implicit world causality remains bounded by the Prompt 5 completeness
assumption. These limitations do not block Prompt 8 algorithm engineering over
the frozen internal scope, but they block deployment/external-validity claims.

## Prompt 8 entry

Prompt 8 may consume selected mode, affected segment IDs, preservable
prefix/suffix, obligations to restore, verified alternative IDs, global
constraints, immediate must-not-execute set and all analysis hashes. It must
not reinterpret `FEASIBLE` as a repair, revive certificates, or override
Safety/HITL/Final Gate. All Prompt 7 safety gates pass, so bounded Prompt 8
entry is allowed.
