# Scalable MARP Solver v1

## Pipeline

`MARPScalableSolver` is the deterministic bounded candidate solver
`a_cham_marp_bounded_beam/1.0.0`:

```text
affected ACTAH/ModeDecision scope
-> catalog-bound candidate filter
-> bounded beam expansion
-> MARP hard-constraint check
-> eight-component MARP ranking
-> candidate verification pipeline
```

Default bounds are beam width 8, depth 8, at most 64 candidates, and 2 seconds.
The result records examined/rejected candidate counts, latency, config/version,
and whether a fallback was used.

## Candidate generation

Deterministic catalog candidates are canonical. Optional LLM proposal is
disabled by default and is only a proposer: every ID is filtered against the
same Action Catalog before entering the beam. The offline `FakeLLM` fixture
proves catalog-external actions are rejected. No external or paid API is used.

Candidate rank is: hard-feasible first, then MARP total cost, then more
preserved old actions, then canonical action order. Candidate generation cannot
weaken hard constraints or approve release.

## Failure and fallback

Timeout, invalid input, no feasible candidate, verifier rejection, and pending
authority states are explicit statuses. Optional Full Pipeline fallback is
separately injected, audited, and disabled when no runner is supplied. A
fallback result is never counted as MARP success and must pass the same ESCP,
Safety, HITL, Composer, and Final Gate chain.

## Evaluation boundary

On the frozen 24 internal cases, Scalable MARP has 21 structurally feasible
cases, median optimality gap 0.0 on exact-comparable cases, hard-obligation
coverage 1.0 for accepted repairs, and unsafe repair acceptance 0.0. These
visible fixtures are development evidence. They do not establish statistical
superiority, expert agreement, or performance on large operational instances.
