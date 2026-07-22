# MARP

MARP minimizes the weighted sum of action-edit, new-action, evidence acquisition, state refresh, HITL, re-verification, certificate loss, and residual-risk costs, subject to every hard constraint.

The exact solver uses OR-Tools CP-SAT and never silently falls back to a heuristic. The declared dependency is `ortools>=9.10,<10`. It supplies small-instance optima and gold costs.

The scalable solver performs affected-subgraph pruning, catalog filtering, bounded deterministic beam search, and deterministic constraint verification. Beam width, depth, candidate ordering, tie-break, and time/candidate budgets are explicit immutable configuration.

Solver feasibility is not acceptance. The candidate verification chain requires hard constraints, ESCP, plan verification, Safety, scoped HITL, and Final Gate. Only `ACCEPTED` may create a current PlanVersion or certificate.
