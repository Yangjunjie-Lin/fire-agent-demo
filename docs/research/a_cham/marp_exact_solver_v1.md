# Exact MARP Solver v1

## Canonical oracle

`MARPExactSolver` is the only exact MARP oracle. It uses OR-Tools CP-SAT
(`ortools>=9.10,<10`; evaluated with 9.15.6755) and the frozen solver identity
`a_cham_marp_cp_sat_oracle/1.0.0`.

Default deterministic configuration:

```text
random_seed = 0
num_search_workers = 1
time_limit_seconds = 10.0
max_positions_extra = 2
log_search_progress = false
```

The solution audit includes solver name/version, config hash, variable and
constraint counts, branches, conflicts, wall time, primary objective, and
primary best bound. Semantic hashes omit wall-clock fields.

## Model

The model creates action-position and occupancy variables, catalog uniqueness,
contiguous positions, frozen-position constraints, mandatory/blocked rules,
invalid precondition exclusions, hard obligation alternatives, and dependency
ordering. Its linear objective implements all eight MARP costs. After the
primary solve, the optimum is fixed and a stable preservation/canonical-order
tie-break is solved.

The resulting plan is rechecked by `MARPConstraintCompiler`. A materialized
hard violation is returned as `INFEASIBLE`, never as an optimal repair.
Unknown evidence/state/HITL facts are reported as pending requirements and do
not become release-ready facts.

## Status semantics

- `OPTIMAL`: CP-SAT proved the frozen primary optimum and completed tie-break.
- `FEASIBLE`: a solution exists but optimality was not proved.
- `TIME_LIMIT`: the configured bound expired; no optimality claim.
- `INFEASIBLE`: hard constraints admit no candidate.
- `INVALID_PROBLEM`: malformed/incomplete provenance or unavailable solver.
- `BLOCK_ONLY`: current execution remains blocked; no candidate plan.
- `NO_REPAIR_REQUIRED`: unchanged candidate, still subject to full gates.

Only `OPTIMAL`, `FEASIBLE`, and `NO_REPAIR_REQUIRED` candidates may proceed to
verification. The solver has no persistence or release authority.

## Evidence and limits

The frozen 24-case internal evaluator reports 0.0 small-instance optimality
gap, deterministic solution hashes, explicit infeasible/timeout/block results,
and objective decomposition agreement. This is a small/medium research oracle;
large instances are routed to the bounded scalable solver. No claim is made
about asymptotic tractability or real-world optimality under missing causes.
