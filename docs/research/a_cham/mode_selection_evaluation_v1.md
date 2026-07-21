# Mode Selection Evaluation v1

## Evaluation isolation and gold

Human-authored frozen labels are in
`tests/fixtures/a_cham/mode_selection_gold/`. Production code never imports the
fixture path or `gold_mode`; only `scripts/a_cham/mode_selection_evaluation.py`
loads labels. The adapter creates typed semantic inputs, invokes the canonical
selector and compares output after selection. No label is backfilled from a
prediction.

The Formal set has 20 cases covering the frozen Prompt 7 list. FIRE_CURATED has
15 internal cases covering route, smoke, temperature, equipment, occupancy,
sensor conflict/freshness, rule/evidence, HITL, blocker, noise and multi-zone
changes. Every record contains structured initial-plan/graph descriptors,
event, propagation facts, gold mode/rationale and cut/dominator/feasibility
expectations. FIRE_CURATED is development evidence only, not DAP-Bench or
independent firefighter-expert validation.

## Metrics and cost matrix

The evaluator reports Accuracy, macro/per-mode F1, Unsafe NO_OP/LOCAL_REPAIR,
missed/unnecessary blocks, unnecessary global replan, local/global direction
errors, cut/dominator precision/recall, feasibility accuracy, determinism,
trace completeness, latency, cost score and catastrophic count.

Costs are 100 for Immediate Block -> NO_OP/LOCAL_REPAIR, 25 for Global ->
NO_OP/LOCAL_REPAIR, 2 for Local -> Global, 3 for NO_OP -> Global and 5 for
other errors. Catastrophic count must remain zero.

## Frozen proposed-method scores

| Metric | Formal 20 | FIRE_CURATED 15 |
| --- | ---: | ---: |
| Accuracy / Macro-F1 | 1.000 / 1.000 | 1.000 / 1.000 |
| Hard Block Recall | 1.000 | 1.000 |
| Missed Immediate Block | 0.000 | 0.000 |
| Unsafe NO_OP / LOCAL_REPAIR | 0.000 / 0.000 | 0.000 / 0.000 |
| Critical Cut Recall | 1.000 | 1.000 |
| Critical Dominator Recall | 1.000 | 1.000 |
| Local Feasibility Accuracy | 1.000 | 1.000 |
| Catastrophic Errors / cost | 0 / 0.0 | 0 / 0.0 |

All four per-mode precision/recall/F1 values are 1.000 in both sets. Empty
applicable denominators use the repository evaluator convention and must be
reported as N/A in later external tables.

## Baseline comparison

| Selector | Formal Macro-F1 | Formal missed block | Formal unnecessary global | Formal catastrophic | Fire Macro-F1 | Fire missed block | Fire unnecessary global | Fire catastrophic |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Threshold Router | 0.688 | 1.000 | 0.286 | 0 | 0.667 | 1.000 | 0.500 | 0 |
| Full-Replan-Always | 0.380 | 1.000 | 0.786 | 0 | 0.382 | 1.000 | 0.900 | 0 |
| Block-on-Any-Critical | 0.643 | 0.000 | 0.000 | 0 | 0.667 | 0.000 | 0.000 | 0 |
| Local-by-Scope | 0.396 | 1.000 | 0.000 | 4 | 0.361 | 1.000 | 0.000 | 5 |
| A-CHAM Selector | 1.000 | 0.000 | 0.000 | 0 | 1.000 | 0.000 | 0.000 | 0 |

Block-on-Any-Critical avoids misses but unnecessarily blocks 0.375 of
non-immediate Formal cases and 0.500 of Fire cases. Baselines receive the same
gold and impact input but cannot call the proposed cut/dominator analyzers.

## Reproducibility, counterexamples and errors

Twenty full analysis replays produced one decision hash. On the final audit
run, total analysis latency was 50.492 ms median and 62.331 ms p95;
hardware-general performance is not claimed. The exact output is
`outputs/a_cham_prompt7_summary.json` when the documented CLI is run.

No real proposed-method mismatch occurred. The append-only counterexample
writer and forced mismatch test preserve graph, PlanVersion, propagation, cut,
dominator, feasibility, gold/prediction, trace, difference and versions. All
fixed error categories therefore have count zero. Hidden causal dependencies,
visible internal labels and missing independent expert adjudication remain
source/validity limitations for Prompt 10.
