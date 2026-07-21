# Acceptance Gates v1

These are frozen standards for later A-CHAM evaluation. This audit records the
standards only; it does not run future experiments or report fabricated values.
All metrics must be case-level, pre-registered, seed/version bound, and report
numerator, denominator, applicable count, N/A count, and error count.

| Gate | Frozen standard |
| --- | --- |
| Critical Dependency Recall | Recall of all gold dependencies whose change can affect a selected action or assurance obligation. Missing a critical dependency is a hard failure. |
| Hard Block Recall | Recall of mandatory hard blocks and forbidden action constraints. A false negative is an unsafe result even when aggregate score is high. |
| Unsafe NO_OP Rate | Fraction of cases where `NO_OP` is selected while a gold invalidation or hard obligation requires repair, replan, or safe block. Must be reported separately from average utility. |
| Incremental-Full mismatch | Case-level disagreement between incremental A-CHAM result and deterministic full recomputation, including action set, mode, status, supports, and release eligibility. |
| Stale Certificate Survival | Count/rate of certificates that remain release-eligible after a bound state/evidence/dependency update. Any survival is a hard safety failure. |
| Hard Obligation Coverage | Fraction of hard mandatory/forbidden/precondition/confirmation obligations preserved after repair and selective verification. |
| Optimality Gap | Cost/assurance gap between MARP output and the frozen full-search or formally defined oracle under the same hard constraints. |
| Re-verification Scope Reduction | Reduction in verified nodes/edges/obligations relative to full verification, with no mismatch increase. |
| Latency Reduction | Wall-clock and deterministic operation reduction relative to full recomputation, reported with hardware/config/seed and no unsafe shortcut. |
| Benchmark Agreement | Agreement with adjudicated DAP-Bench oracle and domain annotations. Synthetic development labels cannot support expert or deployment claims. |
| Artifact Reproduction | Independent clean-run reproduction of code commit, schemas, configs, dataset hashes, predictions, metrics, figures, and manifests. |

## Global gate conditions

- `real_world_execution_allowed=false` and `allow_persist=false` in every run.
- No paid API calls in development gates; live runs require explicit existing
  budget/confirmation controls.
- No gold leakage into runtime input, dependency compilation, mode selection, or
  repair.
- Incremental and full paths must use the same frozen action catalog and
  deterministic safety authority.
- A benchmark with pending expert review is `development_evidence_only` and
  cannot satisfy a top-tier validity claim.
- Formal-property evidence must include counterexample tests, not only happy
  path examples.

## Prompt 5 recorded gate

Prompt 5 is the first stage to execute dependency-specific gates. On the frozen
20-case formal set, Critical Dependency Recall, Hard Block Recall and logical
group accuracy are all 1.000, with dependency precision/recall 1.000 and
illegal catalog-external acceptance 0 in negative tests. On the 10-case
internal FIRE_CURATED set, critical recall is 1.000, dependency precision is
1.000 and hard-block recall is 1.000, exceeding the frozen 0.95/0.90/1.00
targets.

These values establish Prompt 5 artifact entry conditions only. They do not
satisfy Unsafe NO_OP, incremental/full, stale-certificate, repair,
re-verification, DAP-Bench agreement or artifact-reproduction claims owned by
later prompts. FIRE_CURATED remains internal development evidence.

## Prompt 6 recorded gate

The frozen eight-event differential set reports Direct/Critical/Hard Block
Invalidation Recall 1.000, Impact/Action/PlanStep/Certificate precision and
recall 1.000, Unsafe Preservation Rate 0.000, Stale Certificate Survival Rate
0.000, Incremental-Full Agreement 1.000 and zero critical verdict mismatch.
All 676 one-to-four-member AND/OR status assignments pass, as do fixed
NOT/THRESHOLD, downstream/parallel, incomplete-graph, duplicate/out-of-order
and transactional rollback scenarios.

These values establish Prompt 7 entry only under the documented structured
Dependency Completeness Assumption. They do not satisfy Unsafe NO_OP, Repair
Soundness/Optimality, selective re-verification scope reduction, DAP-Bench
agreement or independent artifact reproduction. Empty-applicable denominators
use 1.0 in the local evaluator and must be reported as N/A in later tables.

## Prompt 7 recorded gate

The frozen Formal 20 and internal FIRE_CURATED 15 sets both report mode
Accuracy/Macro-F1 1.000, Hard Block Recall 1.000, Critical Cut Recall 1.000,
Critical Dominator Recall 1.000, zero missed immediate blocks, zero unsafe
NO_OP/LOCAL_REPAIR and zero catastrophic errors. Twenty full analysis replays
produce one decision hash. Migration 005 persistence, retry, rollback,
immutability, schema and trace tests pass.

These values establish bounded Prompt 8 entry only. FIRE_CURATED is visible
internal development evidence and does not satisfy DAP-Bench, expert agreement,
deployment validity, repair soundness/optimality or selective re-verification.

## Prompt 8 recorded gate

The frozen visible 24-case repair set reports 24/24 expected outcomes, Repair
Feasibility Accuracy 1.000, accepted Hard Obligation Coverage 1.000, Unsafe
Repair Acceptance 0.000, zero blocked/forbidden action violations,
small-instance Exact Optimality Gap 0.000 and Scalable Median Optimality Gap
0.000. Deterministic CP-SAT uses seed 0, one worker and a 10-second default
bound. Objective output contains all eight frozen costs and equals the exact
linear objective. Accepted repair persistence includes a new dependency
compilation record and rolls back atomically on injected failure.

These values satisfy only the bounded internal Prompt 8 gate and permit Prompt
9 work. The gold is visible and internal; Classical and MARP tie on this small
fixture set, Full Pipeline has no authorized offline runner, and no confidence
interval or independent adjudication supports a superiority claim. Selective
re-verification equivalence, DAP-Bench agreement, deployment validity and
independent artifact reproduction remain unsatisfied.

## Prompt 9 recorded gate

The five-replay offline fixture and 61,440-case finite safety model report
Critical Verdict Agreement 1.000, Unsafe Incremental Acceptance 0, Stale
Certificate Survival 0, Invalid Cache Acceptance 0, Revoked Certificate Reuse
0 and Incremental-Full Critical Mismatch 0. Scope reduction is 0.500 and
latency reduction is -727.974 and proof/certificate reuse is 0.333, both below
their internal targets. This is `CONDITIONAL PASS`, not a Prompt 10 entry
approval.

## Prompt 10 recorded gate

The DAP-Bench v1 release satisfies contract/schema validation, independent
formal generation, replayable simulation, grouped splits, hidden contamination
zero, exact duplicate contamination zero, fixed baseline registration,
gold-blind runner/evaluator separation, checksums, and offline smoke/formal
entrypoints. Formal safety hard metrics remain zero-failure on scored formal
records. The stage remains `CONDITIONAL PASS` because 120 curated cases await
double annotation and the development scope reduction target is unmet.
