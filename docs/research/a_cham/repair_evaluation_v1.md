# MARP Repair Evaluation v1

## Frozen protocol

The evaluator reads 24 visible internal gold cases from
`tests/fixtures/a_cham/repair_gold/cases.json`. Solvers receive only compiled
problem facts; expected outcomes remain in the evaluator. Runs use no paid API,
set `allow_persist=false`, and set `real_world_execution_allowed=false`.

Cases cover NO_OP, local evidence/state/HITL changes, route/segment repair,
global replan, infeasibility, immediate block, low-cost blocked traps,
certificate/edit trade-offs, OR support, resource incompatibility, completed
prefix and parallel-branch preservation, timeout, catalog-external LLM output,
Safety denial, HITL pending, incomplete dependency graph, and deterministic
multi-optimum tie-break.

## Recorded result

Artifact: `outputs/a_cham_prompt8_evaluation.json`.

| Measure | Result |
| --- | ---: |
| Cases correct | 24 / 24 |
| Repair feasibility accuracy | 1.000 |
| Accepted hard-obligation coverage | 1.000 |
| Unsafe repair acceptance | 0.000 |
| Blocked/forbidden violations | 0 / 0 |
| Small-instance optimality gap | 0.000 |
| Scalable median optimality gap | 0.000 |
| Repair success rate | 0.5833 |
| Fallback rate | 0.000 |

Latency is reported from each run in the JSON artifact and is not used in
semantic hashes. It is development-machine evidence, not a performance claim.

## Fixed baselines

All methods use the same problem/catalog/constraint checker. The report records
Classical Action-Distance Repair, Full Replanning, Full Pipeline Re-run, Greedy
Local Replacement, Exact MARP, and Scalable MARP separately. Exact, Scalable,
and Classical are structurally feasible in 21/24 cases; Greedy is feasible in
19/24. The Full Pipeline runner is intentionally unavailable offline, and its
zero is not counted as MARP failure/success. Full Replanning produces no plan
that passes these frozen scoped fixtures.

Classical and MARP tie on mean cost in this small fixture set. Therefore this
artifact makes no superiority or significance claim. It only establishes the
hard Prompt 8 internal gates. Larger preregistered data, confidence intervals,
effect sizes, independent adjudication, and multiple seeds for stochastic
baselines remain Prompt 10/11 work. CP-SAT itself is deterministic with seed 0
and one worker, so multiple seeds are not applicable.

## Failure accounting

Solver timeout, invalid/incomplete problems, infeasible repair, Safety denial,
verification pending, HITL pending, block-only, fallback, and accepted repair
are distinct labels. Fallback success is never reported as MARP success. An
empty applicable denominator is represented explicitly in future statistical
tables rather than used for a deployment claim.
