# MARP Cost Model v1

## Frozen objective

For feasible plan `pi`, the primary objective is:

```text
C(pi) = C_edit + C_new + C_evidence + C_state + C_hitl
      + C_reverify + C_certificate + C_residual_risk
```

All components are non-negative integers. `total_cost` must equal exactly their
sum. Hard constraints are never converted to soft penalties.

| Component | Frozen semantics | Default unit cost |
| --- | --- | --- |
| `action_edit_cost` | delete, positional replacement, reorder, parameter and predecessor changes | delete 5; replace 8; reorder 3; parameter 1; predecessor 1 |
| `new_action_cost` | selected action absent from the old plan, by catalog type | default 10; emergency 12; verification 6; human confirmation 4 |
| `evidence_cost` | explicitly pending new evidence acquisition, not existing support | 4 per acquisition |
| `state_refresh_cost` | explicitly pending state refresh, not existing valid state | 4 per refresh |
| `hitl_cost` | explicitly required new confirmation | 6 per confirmation |
| `reverification_cost` | frozen scope factor times verification unit cost | 5 per scope unit |
| `certificate_loss_cost` | old action certificate preservation opportunity lost | 7 per removed old action |
| `residual_risk_cost` | catalog residual risk times weight and integer scale | weight 10; scale 1000 |

The versioned `MARPCostConfig` stores every coefficient and its SHA-256
semantic hash. Existing `supporting_evidence_chunk_ids` and
`supporting_state_ids` are not acquisition costs. Only explicit
`required_evidence_acquisition_ids`/`required_new_evidence` and
`required_state_refresh_ids`/`required_state_refreshes` are charged.

## Exact encoding

CP-SAT presence, position, delete, replace, reorder, changed-plan, acquisition,
refresh, confirmation, certificate-loss, and risk expressions use the same
integer coefficients as `evaluate_plan_cost`. The exact solver records both
the objective and bound. A regression test requires the solver objective to
equal the emitted decomposition and requires zero gap for an optimal result.

The secondary deterministic objective applies only after fixing the optimal
primary cost: retain old actions first, then canonical position/action order.
Timing fields are excluded from solution hashing.

## Interpretation limits

Weights are frozen research configuration, not elicited operational utility.
Certificate preservation is a potential until the new certificate compilation
and Final Gate succeed. Residual-risk values are catalog inputs, not a new
safety verdict. Cost comparison is meaningful only under the same catalog,
state, evidence, rules, verifier, and config hash.
