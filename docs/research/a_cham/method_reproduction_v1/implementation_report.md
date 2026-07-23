# Implementation Report

## Outcome

The existing assurance implementation was retained as canonical. This work added the missing method contract layer, a single top-level transition engine, one shared four-valued truth table, explicit proof projection, exact k-of-n proof terms, immutable lifecycle assertions, a process-wide offline transport guard, versioned JSON schemas, property evidence, and compact deterministic method-validation artifacts.

## Offline validation

- Existing assurance and DAP-Bench baseline before changes: 362 passed.
- Integrated assurance and DAP-Bench regression after changes: 389 passed.
- Additional authority-boundary architecture regression: 26 passed.
- Synthetic trajectory validation: 35 cases, all four modes covered, zero incorrect modes.
- MARP validation: 12 exact cases and 12 scalable comparisons, zero accepted hard-obligation violations, observed maximum gap 0.
- Re-verification validation: 20 differential cases, full agreement 1.0, unsafe reuse 0.

These are method checks, not formal evaluation results. `formal_result=false`; paid API, DeepEval Judge, and remote embedding call counts are zero.

## Canonical additions

- `src/fire_agent_demo/runtime/assurance/a_cham`: transition, invariants, lifecycle façade.
- `src/fire_agent_demo/runtime/assurance/graph/logic.py`: unique four-valued semantics.
- `src/fire_agent_demo/runtime/assurance/mode_selection/projection.py`: explicit logic-node projection.
- `schemas/a_cham_method_v1`: ten frozen interchange schemas.
- `tests/assurance/a_cham`: contract, truth-table, transition, authority, API prohibition, and property evidence.
- `scripts/a_cham/run_method_reproduction_v1.py`: immutable offline evidence generator.
